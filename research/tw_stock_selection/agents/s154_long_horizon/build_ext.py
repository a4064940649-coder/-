#!/usr/bin/env python3
"""S154-E2 延伸面板與營收合併檔（SPEC 第九節 E2-2、E2-3）。只寫 scratchpad；不算報酬、不跑引擎。python3 -I -B build_ext.py → ext_panel_check.json"""
import json, glob, shutil, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; RS = HERE.parent.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
SRC = TMP / 's75' / 'cache_cont'; OUT = TMP / 's154' / 'cache_ext'; OUT.mkdir(parents=True, exist_ok=True)
A0, A1 = '2005-01-03', '2006-12-29'
z = np.load(SRC / 'panel_cs.npz', allow_pickle=False); idx = pd.DatetimeIndex(z['IDX']); cols = np.array(z['COLS']).astype(str)
assert str(idx[0].date()) == '2007-01-02'
dp = RS / 'data_panel/panel'; rd = lambda f: pd.read_parquet(dp / f).loc[A0:A1]
dc = rd('close_raw.parquet'); keep = dc.columns[dc.notna().any()]
dc = dc[keep]; do = rd('open.parquet')[keep]; dh = rd('high.parquet')[keep]; dv = rd('value.parquet')[keep]; dr = rd('ret.parquet')[keep]
pidx = dc.index; assert (str(pidx[0].date()), str(pidx[-1].date())) == (A0, A1) and pidx[-1] < idx[0]
ALL = np.array(sorted(set(cols) | set(keep)), dtype=str); ai = {c: j for j, c in enumerate(ALL)}
jo = np.array([ai[c] for c in cols]); jp = np.array([ai[c] for c in keep]); n0 = len(pidx); TT = n0 + len(idx); NN = len(ALL)
C2 = dc.to_numpy(float); r2 = dr.to_numpy(float)
with np.errstate(invalid='ignore', divide='ignore'):
    chg = C2 - C2 / (1 + r2)
pre = dict(C=C2, O=do.to_numpy(float), H=dh.to_numpy(float), AMT=dv.to_numpy(float), CHG=np.where(np.isfinite(chg), np.round(chg, 4), np.nan))
B = {}
for k in ('O', 'H', 'L', 'C', 'VOL', 'AMT', 'CHG'):
    X = np.full((TT, NN), np.nan)
    if k in pre: X[:n0, jp] = np.where(np.isfinite(C2), pre[k], np.nan)
    X[n0:, jo] = z[k]; B[k] = X
MK = np.zeros((TT, NN), np.int8); MK[:n0, jp] = np.isfinite(C2).astype(np.int8); MK[n0:, jo] = z['MK']
FIDX = pidx.append(idx); assert FIDX.is_monotonic_increasing and FIDX.is_unique
np.savez_compressed(OUT / 'panel_cs.npz', IDX=FIDX.values.astype('datetime64[ns]'), COLS=ALL, MK=MK, **B)
shutil.copy2(SRC / 'e50_ohlc.csv', OUT / 'e50_ohlc.csv')
zi = np.load(SRC / 'innov.npz', allow_pickle=False); assert np.array_equal(zi['COLS'].astype(str), cols)
IN = np.zeros((n0 + zi['A'].shape[0], NN), bool); IN[n0:, jo] = zi['A']
np.savez_compressed(OUT / 'innov.npz', A=IN, IDX=np.r_[pidx.values.astype('datetime64[ns]'), zi['IDX']], COLS=ALL, codes=zi['codes'], names=zi['names'])
# ---- 營收合併檔
REV = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
r = pd.read_csv(REV, dtype=str); assert r['month'].min() == '2005-01-01'
fr = []
for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/revenue_raw/first/early/revenue/200[34]-*_*.csv.gz'))):
    d = pd.read_csv(f, dtype=str); mk = {'twse': 'sii', 'tpex': 'otc'}[Path(f).name.split('_')[1].split('.')[0]]
    assert (d['market'] == Path(f).name.split('_')[1].split('.')[0]).all()
    fr.append(pd.DataFrame(dict(month=d['period'] + '-01', market=mk, code=d['stock_id'], name=d['name'], revenue_k_twd=d['當月營收'])))
ea = pd.concat(fr, ignore_index=True); assert ea['month'].min() == '2003-01-01' and ea['month'].max() == '2004-12-01'
assert not ea.duplicated(['month', 'market', 'code']).any()
m = pd.concat([ea, r], ignore_index=True)[list(r.columns)]; m.to_csv(OUT / 'tw_revenue_ext.csv', index=False)
back = pd.read_csv(OUT / 'tw_revenue_ext.csv', dtype=str); assert back[back['month'] >= '2005-01-01'].reset_index(drop=True).equals(r.fillna(np.nan).reset_index(drop=True)) or (back[back['month'] >= '2005-01-01'].reset_index(drop=True).fillna('') == r.reset_index(drop=True).fillna('')).all().all()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
info = dict(range=[str(FIDX[0].date()), str(FIDX[-1].date())], T=int(TT), N=int(NN), n_pre_rows=int(n0), n_s75_rows=int(len(idx)), n_s75_cols=int(len(cols)), n_new_cols=int(NN - len(cols)),
            new_cols=sorted(set(keep) - set(cols)), pre_codes=int(len(keep)), pre_cells=int(np.isfinite(C2).sum()), pre_chg_nan=int((np.isfinite(C2) & ~np.isfinite(chg)).sum()),
            pre_codes_by_year={y: int(dc[dc.index.year == y].notna().any().sum()) for y in (2005, 2006)},
            s75_block_unchanged=bool(all(np.array_equal(B[k][n0:, jo], z[k], equal_nan=True) for k in B) and np.array_equal(MK[n0:, jo], z['MK'])),
            rev=dict(early_rows=int(len(ea)), early_sii=int((ea['market'] == 'sii').sum()), early_otc=int((ea['market'] == 'otc').sum()), strategy_rows=int(len(r)), merged_rows=int(len(m))),
            sha256={f: sha(OUT / f) for f in ('panel_cs.npz', 'innov.npz', 'tw_revenue_ext.csv')}, inputs_sha256=dict(tw_revenue=sha(REV), s75_cache_panel=sha(SRC / 'panel_cs.npz')))
(HERE / 'ext_panel_check.json').write_text(json.dumps(info, ensure_ascii=False, indent=1)); info['new_cols'] = info['new_cols'][:40]; print(json.dumps(info, ensure_ascii=False, indent=1))
