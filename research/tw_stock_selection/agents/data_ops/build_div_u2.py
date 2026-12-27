#!/usr/bin/env python3
"""資料組 D-477 ①（A2、A3）：上市減資資料版本草稿 DATAVER-DIV-U2。不連網、不算報酬、不改任何舊檔。
U2＝現用檔 raw/twse_reduce/twse_reduce_events.csv 逐位元照搬（在後）＋ 2015-08-23 以前的官方原檔（events_raw early/reduce 2011～2014、universe/reduce 2015-01～04）。
同一天同代號重複時留最後一筆（同 cslib.load_reduce）。欄位與現用檔相同。另做：和官方日 K 的停牌、前收、漲跌停價對照；找出「像減資但表內沒有」的停牌跳價。
用法（研究中心根目錄）：python3 -I -B agents/data_ops/build_div_u2.py <全新的輸出資料夾>"""
import glob, gzip, hashlib, io, json, sys
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parents[2]; OUT = Path(sys.argv[1]); OUT.mkdir(parents=True)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda f: pd.read_csv(f, dtype=str, keep_default_na=False)
E = R / 'raw/tsd_extra_new/7e6e6ed4/events_raw/first'; N0 = R / 'raw/twse_reduce/twse_reduce_events.csv'; nb = N0.read_bytes(); n0 = pd.read_csv(io.BytesIO(nb), dtype=str)
assert sha(nb) == '9044fa822fdcefa610232b08a79a1ed51a843f5e7d4e891af54f6b23ca2edd45' and nb.startswith(b'date,code,prev_close,ref_price,reason\n')
def load(sub):
    fs = sorted((E / sub).glob('*.csv.gz')); d = pd.concat([rd(f).assign(f=f.name) for f in fs], ignore_index=True); assert (d['date'] == d['f'].str[:10]).all(); return d, fs
early, fe = load('early/reduce'); uni, fu = load('universe/reduce')
src = pd.concat([early, uni[uni['date'] < n0['date'].min()]], ignore_index=True).rename(columns={'stock_id': 'code', 'pre_close': 'prev_close'}); raw_n = len(src)
dup = src[src.duplicated(['date', 'code'], keep=False)]
conflict = [k for k, g in dup.groupby(['date', 'code']) if g[['prev_close', 'ref_price', 'reason']].drop_duplicates().shape[0] > 1]
add = src.drop_duplicates(['date', 'code'], keep='last').sort_values(['date', 'code']).reset_index(drop=True); assert not set(zip(add.date, add.code)) & set(zip(n0.date, n0.code)) and not conflict
body = add[['date', 'code', 'prev_close', 'ref_price', 'reason']].to_csv(index=False, lineterminator='\n').encode(); out = body + nb.split(b'\n', 1)[1]; (OUT / 'twse_reduce_events_U2.csv').write_bytes(out)
z = pd.read_csv(io.BytesIO(out), dtype=str); assert z.tail(len(n0)).reset_index(drop=True).equals(n0) and not z.duplicated(['date', 'code']).any()
# ---- 重疊期：上游原檔對現用檔
u = uni[uni['date'] >= n0['date'].min()].drop_duplicates(['date', 'stock_id'], keep='last'); m = u.merge(n0[n0.reason != '面額變更'], left_on=['date', 'stock_id'], right_on=['date', 'code'], how='outer', indicator=True, suffixes=('', '_n'))
both = m[m._merge == 'both']; same = lambda a, b: np.isclose(pd.to_numeric(a), pd.to_numeric(b), atol=1e-9)
ov = dict(both=len(both), all_same=int((same(both.pre_close, both.prev_close) & same(both.ref_price, both.ref_price_n) & (both.reason == both.reason_n)).sum()), only_upstream=m[m._merge == 'left_only'][['date', 'stock_id']].values.tolist(), only_N0=m[m._merge == 'right_only'][['date', 'code']].values.tolist())
# ---- 官方日 K 對照（2010-10～2015-08）
ks = [f for y in range(2010, 2015) for f in sorted(glob.glob(str(R / f'raw/tsd_extra_new/7e6e6ed4/daily_early/{y}/*.parquet')))] + [f for f in sorted(glob.glob(str(R / 'raw/tsd_extra/daily/2015/*.parquet'))) if f[-10:-8] <= '08']
K = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'change', 'volume']) for f in ks]); K['date'] = K.date.astype(str).str[:10]; K = K[(K.market == 'twse') & K.code.str.fullmatch(r'[1-9]\d{3}')]
days = sorted(K.date.unique()); di = {d: i for i, d in enumerate(days)}; T = K[pd.to_numeric(K.close, errors='coerce') > 0].drop_duplicates(['date', 'code']).sort_values(['code', 'date']); T['i'] = T.date.map(di)
g = T.groupby('code'); T['pc'] = g.close.shift(1); T['gap'] = T.i - g.i.shift(1) - 1; TK = T.set_index(['date', 'code']); rows = []
for r in add.itertuples():
    k = (r.date, r.code); e = dict(date=r.date, code=r.code, reason=r.reason, prev_close=float(r.prev_close), ref_price=float(r.ref_price))
    if k in TK.index:
        t = TK.loc[k]; e.update(traded=1, k_prev_close=t.pc, k_open=t.open, k_change=t.change, halt_days=t.gap, prev_ok=int(abs(t.pc - e['prev_close']) < 0.005), in_limit=int(t.low >= float(r.limit_down) - 0.005 and t.high <= float(r.limit_up) + 0.005), will_change=int(abs((t.close - e['ref_price']) - (t.change or 0)) > 0.005))
    else: e.update(traded=0)
    rows.append(e)
C = pd.DataFrame(rows); C.to_csv(OUT / 'check_vs_daily.csv', index=False, lineterminator='\n')
# ---- 像減資但沒有列的：停 ≥5 個交易日、復牌收盤對前收跳動 >10.5%、漲跌價差 0
S = T[(T.gap >= 5) & ((T.close / T.pc - 1).abs() > 0.105) & (T.change.fillna(0) == 0) & (T.date >= '2011-01-01') & (T.date < n0['date'].min())]; key = set(zip(add.date, add.code))
X = S[[k not in key for k in zip(S.date, S.code)]][['date', 'code', 'pc', 'open', 'close', 'gap']]; X.to_csv(OUT / 'unexplained_halt_jumps.csv', index=False, lineterminator='\n')
info = dict(N0_sha256=sha(nb), U2_sha256=sha(out), rows_U2=len(z), rows_N0=len(n0), rows_added=len(add), source_rows=raw_n, same_day_duplicates=[list(k) for k in dup.groupby(['date', 'code']).groups], duplicate_conflicts=conflict,
            added_by_year=add.date.str[:4].value_counts().sort_index().to_dict(), added_by_reason=add.reason.value_counts().to_dict(), added_range=[add.date.min(), add.date.max()], overlap_upstream_vs_N0=ov,
            daily_check=dict(events=len(C), traded=int(C.traded.sum()), prev_close_ok=int(C.prev_ok.sum()), within_limits=int(C.in_limit.sum()), halted_5d_plus=int((C.halt_days >= 5).sum()), daily_change_zero=int((C.k_change.fillna(-1) == 0).sum()), engine_cells_changed=int(C.will_change.sum()), not_ok=C[(C.traded == 0) | (C.prev_ok != 1) | (C.in_limit != 1)].to_dict('records')),
            halt_jump_like=dict(total=len(S), explained=len(S) - len(X), unexplained=len(X), unexplained_by_year=X.date.str[:4].value_counts().sort_index().to_dict()), ex_ref_price_present=add[add.ex_ref_price != ''][['date', 'code', 'ref_price', 'open_base', 'ex_ref_price']].values.tolist(),
            sources={str(f.relative_to(R)): sha(f.read_bytes()) for f in fe + [f for f in fu if f.name[:10] < n0['date'].min()]}, program_sha256=sha(Path(__file__).read_bytes()))
(OUT / 'div_u2_info.json').write_text(json.dumps(info, ensure_ascii=False, indent=1, default=str)); print(json.dumps({k: v for k, v in info.items() if k != 'sources'}, ensure_ascii=False, indent=1, default=str)); print(X.to_string())
