#!/usr/bin/env python3
"""資料組（MON_SITE_PX_REVIEW P1～P5）：PX-U1 的漲跌價差更正清單與補充實測。只算筆數與相符，不算任何報酬。
- P1：重疊格（N0 已有收盤）中漲跌價差與官方不同或 N0 為空者 → 更正清單（以官方值為準），兩份面板（S75 cache_cont、S154 cache_ext）各核一次。
- P2：S154 面板的缺格是否與補丁同一組 19,024 鍵。
- P3：逐年涵蓋（分母＝官方早期日 K 有成交的上市四碼）。
- P5：補丁格中屬 DIV-U1 除權息事件日的格數；漲跌價差對不上（≠ 收盤 − 前一成交收盤）且不是除權息的格，及其中跳動 > 10.5% 者。
用法：python3 -I -B build_px_u1_fix.py <research 目錄> <S75 panel_cs.npz> <S154 panel_cs.npz> <輸出資料夾>"""
import sys, os, glob, gzip, json, hashlib, collections
import numpy as np, pandas as pd, pyarrow.parquet as pq
RS, P75, P154, OUT = sys.argv[1:5]
sha = lambda b: hashlib.sha256(b).hexdigest()
fsha = lambda p: sha(open(p, 'rb').read())
K = pd.concat([pq.read_table(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change']).to_pandas()
               for f in sorted(glob.glob(os.path.join(RS, 'raw/tsd_extra_new/7e6e6ed4/daily_early/*/*.parquet')))])
K['date'] = K.date.astype(str); K['code'] = K.code.astype(str)
K = K[(K.market == 'twse') & K.code.str.fullmatch(r'[1-9]\d{3}')].sort_values(['code', 'date'])
K['prev_close'] = K.groupby('code').close.transform(lambda s: s.where(s > 0).ffill().shift(1))
T = K[(K.close > 0) & (K.date >= '2007-01-01') & (K.date <= '2014-12-31')]
patch = pd.read_csv(os.path.join(RS, 'agents/data_ops/dataver/PX-U1/px_patch_U1.csv.gz'), dtype={'code': str})
pk = set(zip(patch.date, patch.code)); codes = set(patch.code)
info = {}
def load(p):
    z = np.load(p, allow_pickle=False)
    return dict(C=z['C'], CHG=z['CHG'], idx=pd.DatetimeIndex(z['IDX']).strftime('%Y-%m-%d'), cols=z['COLS'].astype(str), sha=fsha(p))
corr = {}
for lab, p in (('S75', P75), ('S154', P154)):
    z = load(p); di = {d: i for i, d in enumerate(z['idx'])}; ci = {c: j for j, c in enumerate(z['cols'])}
    has = np.zeros(len(T), bool); chg = np.full(len(T), np.nan)
    for n, (d, c) in enumerate(zip(T.date, T.code)):
        i = di.get(d); j = ci.get(c)
        if i is not None and j is not None and np.isfinite(z['C'][i, j]):
            has[n] = True; chg[n] = z['CHG'][i, j]
    miss = set(zip(T.date[~has], T.code[~has]))
    cov = {}
    for y, g in T.assign(h=has).groupby(T.date.str[:4]):
        cov[y] = dict(denominator=int(len(g)), n0=int(g.h.sum()), n0_pct=round(g.h.mean() * 100, 2))
    sel = has & T.code.isin(codes).to_numpy()
    o = T[sel].assign(n0_chg=chg[sel])
    bad = o[~((o.n0_chg - o.change).abs() < 1e-6)]
    rows = [dict(date=r.date, code=r.code, field='CHG', n0_value=(None if np.isnan(r.n0_chg) else float(r.n0_chg)), official_value=float(r.change),
                 kind=('補空' if np.isnan(r.n0_chg) else '改值'), close=float(r.close), prev_close=(None if np.isnan(r.prev_close) else float(r.prev_close)))
            for r in bad.itertuples()]
    corr[lab] = rows
    info[lab] = dict(panel_sha256=z['sha'], panel_shape=list(z['C'].shape), panel_range=[z['idx'][0], z['idx'][-1]],
                     missing_cells=len(miss), missing_equals_patch_keys=bool(miss == pk), coverage_by_year=cov,
                     overlap_cells_49=int(sel.sum()), chg_corrections=len(rows), chg_change_value=sum(r['kind'] == '改值' for r in rows),
                     chg_fill_blank=sum(r['kind'] == '補空' for r in rows), correction_dates=sorted({r['date'] for r in rows}))
same = [(r['date'], r['code'], r['official_value']) for r in corr['S75']] == [(r['date'], r['code'], r['official_value']) for r in corr['S154']]
info['corrections_same_keys_both_panels'] = bool(same)
cdf = pd.DataFrame(corr['S75'])
cb = cdf.to_csv(index=False).encode('utf-8'); open(os.path.join(OUT, 'px_chg_corrections_U1.csv'), 'wb').write(cb)
info['corrections_csv_sha256'] = sha(cb)
if not same:
    cb2 = pd.DataFrame(corr['S154']).to_csv(index=False).encode('utf-8'); open(os.path.join(OUT, 'px_chg_corrections_U1_S154.csv'), 'wb').write(cb2)
    info['corrections_S154_csv_sha256'] = sha(cb2)
# P5
sys.path.insert(0, os.path.join(RS, 'agents', 'o_ext_canslim_xs')); import cslib
ev = cslib.load_twt49u(os.path.join(RS, 'agents/data_ops/dataver/DIV-U1/twse-exright'))
ek = set(zip(ev.date.dt.strftime('%Y-%m-%d'), ev.code))
pt = patch.merge(K[['date', 'code', 'prev_close']], on=['date', 'code'], how='left')
pt['is_exdiv'] = [k in ek for k in zip(pt.date, pt.code)]
pt['diff'] = (pt.change - (pt.close - pt.prev_close)).abs()
mis = pt[pt.prev_close.notna() & (pt['diff'] > 0.005) & ~pt.is_exdiv].copy()
mis['jump_pct'] = (mis.close / mis.prev_close - 1) * 100
info['P5'] = dict(patch_exdiv_cells=int(pt.is_exdiv.sum()), exdiv_cells_change_zero=int((pt.is_exdiv & (pt.change == 0)).sum()),
                  mismatch_not_exdiv=int(len(mis)), mismatch_jump_over_10_5pct=int((mis.jump_pct.abs() > 10.5).sum()),
                  patch_first_day_no_prev=int(pt.prev_close.isna().sum()))
mb = mis[['date', 'code', 'close', 'prev_close', 'change', 'jump_pct']].round(4).to_csv(index=False).encode('utf-8')
open(os.path.join(OUT, 'px_patch_unexplained_chg_U1.csv'), 'wb').write(mb); info['P5']['unexplained_csv_sha256'] = sha(mb)
json.dump(info, open(os.path.join(OUT, 'px_fix_info.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(info, ensure_ascii=False, indent=1)[:4000])
