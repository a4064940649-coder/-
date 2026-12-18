#!/usr/bin/env python3
"""S156 步驟 0：逐年資料覆蓋表（不算任何報酬）。python3 -I -B s0_coverage.py → coverage.csv、coverage.json"""
import sys, json, glob
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import s156lib as X
HERE = X.HERE; RS = X.RS
isstk = lambda c: len(c) == 4 and c.isdigit() and c[0] != '0'
YRS = list(range(2006, 2027))
# ---- 營收（策略用檔 2005-01 起；延伸合併檔 2003-01 起）
r = pd.read_csv(X.REVX, dtype=str); r = r[r['code'].map(isstk)]; r['y'] = r['month'].str[:4].astype(int)
r = r[pd.to_numeric(r['revenue_k_twd'], errors='coerce') > 0]
rev_last = r.groupby('code')['month'].max()
# ---- 價格：上市＝延伸面板 MK==1；上櫃＝ext_tpex_hist（2007-07～2014）＋官方面板 MK==2（2015 起）
z = np.load(X.EXT / 'panel_cs.npz'); idx = pd.DatetimeIndex(z['IDX']); cols = z['COLS'].astype(str); MK = z['MK']; C = z['C']
tw = {y: set(cols[((MK == 1) & np.isfinite(C))[idx.year == y].any(0)]) for y in YRS}
last = {}
for j, c in enumerate(cols):
    w = np.flatnonzero((MK[:, j] > 0) & np.isfinite(C[:, j]))
    if len(w): last[c] = idx[w[-1]]
zo = np.load('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/eng/cache/panel_cs.npz'); oi = pd.DatetimeIndex(zo['IDX']); oc = zo['COLS'].astype(str); OM = zo['MK']; OC = zo['C']
keep = oi <= idx[-1]
otc = {y: set() for y in YRS}
for y in YRS:
    if y >= 2015:
        otc[y] = set(c for c in oc[((OM == 2) & np.isfinite(OC))[keep & (oi.year == y)].any(0)] if isstk(c))
for j, c in enumerate(oc):
    w = np.flatnonzero((OM[:, j] > 0) & np.isfinite(OC[:, j]) & keep)
    if len(w) and isstk(c): last[c] = max(last.get(c, oi[w[-1]]), oi[w[-1]])
for f in sorted(glob.glob(str(RS / 'raw/ext_tpex_hist/tables/daily/*/*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'close']); d = d[d['close'] > 0]; d = d[d['code'].map(isstk)]
    y = int(Path(f).parent.name); otc[y] |= set(d['code'])
    for c, dt in d.groupby('code')['date'].max().items():
        dt = pd.Timestamp(dt); last[c] = max(last.get(c, dt), dt)
END = pd.Timestamp('2026-10-01')
dead = set(c for c, d in last.items() if d < END)
rows = []
for y in YRS:
    ry = r[r['y'] == y]; row = dict(year=y)
    for mk, tag, px in (('twse', 'sii', tw[y]), ('otc', 'otc', otc[y])):
        rv = set(ry[ry['market'] == tag]['code']); rall = set(ry['code'])
        pxd = px & dead
        row.update({f'{mk}_rev_n': len(rv), f'{mk}_rev_later_delisted': len(rv & dead), f'{mk}_rev_no_price_ever': len(rv - set(last)),
                    f'{mk}_px_n': len(px), f'{mk}_px_later_delisted': len(pxd),
                    f'{mk}_px_with_rev_pct': round(100 * len(px & rall) / len(px), 1) if px else None,
                    f'{mk}_px_later_delisted_with_rev_pct': round(100 * len(pxd & rall) / len(pxd), 1) if pxd else None,
                    f'{mk}_px_survivor_with_rev_pct': round(100 * len((px - dead) & rall) / len(px - dead), 1) if px - dead else None})
    rows.append(row)
cov = pd.DataFrame(rows); cov.to_csv(HERE / 'coverage.csv', index=False)
# ---- 現行股池內 SURGE 算得出來的家數（訊號日；不看報酬）
P, U = X.load(); out_u = {}
for rule in ('B2', 'MASK'):
    F = X.surge(P, rule); Z = F['S']['STD']; av = F['av']; rec = []
    for m in Z.index:
        k = av[m]
        if k >= P.T or k < 61: continue
        s = Z.loc[m].to_numpy(); u = U[k]; fin = u & np.isfinite(s)
        dd = np.array([c in dead for c in P.COLS])
        rec.append(dict(month=str(m), sig_date=str(P.IDX[k].date()), year=int(P.IDX[k].year), n_univ=int(u.sum()), n_surge=int(fin.sum()), n_univ_later_delisted=int((u & dd).sum()), n_surge_later_delisted=int((fin & dd).sum())))
    d = pd.DataFrame(rec); d.to_csv(HERE / f'coverage_universe_{rule}.csv', index=False)
    out_u[rule] = d.groupby('year')[['n_univ', 'n_surge', 'n_univ_later_delisted', 'n_surge_later_delisted']].mean().round(1).reset_index().to_dict('records')
info = dict(end_for_delisted=str(END.date()), n_codes_with_price=len(last), n_later_delisted=len(dead),
            rev_last_month_year_counts=rev_last[rev_last < '2026-06-01'].str[:4].value_counts().sort_index().to_dict(), rev_file_last_month=r['month'].max(),
            rev_codes=int(r['code'].nunique()), delisted_last_price_year_counts=pd.Series([d.year for c, d in last.items() if c in dead]).value_counts().sort_index().to_dict(),
            universe_by_year=out_u, exceptions_first=str(min(cslib.deadline_exceptions())) if hasattr(X.cslib, 'deadline_exceptions') else None) if False else None
from s156lib import cslib
info = dict(end_for_delisted=str(END.date()), n_codes_with_price=len(last), n_later_delisted=len(dead),
            rev_last_month_year_counts={k: int(v) for k, v in rev_last[rev_last < '2026-06-01'].str[:4].value_counts().sort_index().items()}, rev_file_last_month=r['month'].max(),
            rev_codes=int(r['code'].nunique()), delisted_last_price_year_counts={int(k): int(v) for k, v in pd.Series([d.year for c, d in last.items() if c in dead]).value_counts().sort_index().items()},
            universe_by_year=out_u, deadline_exceptions={str(k): str(v.date()) for k, v in cslib.deadline_exceptions().items()})
(HERE / 'coverage.json').write_text(json.dumps(info, ensure_ascii=False, indent=1))
pd.set_option('display.width', 300); print(cov.to_string()); print(json.dumps({k: v for k, v in info.items() if k != 'universe_by_year'}, ensure_ascii=False))
for rule in out_u: print(rule, pd.DataFrame(out_u[rule]).to_string())
