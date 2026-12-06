#!/usr/bin/env python3
"""MON-D03 檢查 4：第二來源交叉比對（本機沒有另一份上櫃 2015 前日 K，用可交叉的欄位）。
 (a) tsd_extra/otc_exright 的 prev_close（除權息前收盤，上游 jb7k 倉庫，2008～2014）vs 本表該股除權息日前最後一個有成交收盤
 (b) tsd_extra/per_tpex_early（2012～2014）：同一財報季下 本益比 日變動比 ＝ 收盤 日變動比
 (c) ext_ownership 上游 foreign_holding 月底 issued_shares（上櫃官方 qfii 端點，2007-05 起）vs 本表 shares
 (d) tsd_extra/margin_tpex_early（2007-07～2014）：融資買進＋融券賣出（張）×1000 ≤ 成交股數；有融資券交易者當日必須有列
 (e) 抽樣表：≥30 個 日期×代號，涵蓋 2007、2008、2011、2014，列出 本表收盤／成交量 與第二來源值
python3 -I -B monitor/m04_second_source.py → monitor/out_m04.json、monitor/sample_m04.csv"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent.parent
RAW = H.parent
OUT = Path(__file__).resolve().parent
res = {}
P = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(H / 'tables/daily/*/*.parquet')))], ignore_index=True)
P['date'] = pd.to_datetime(P.date)
P = P.sort_values(['code', 'date']).reset_index(drop=True)

# (a)
ex = pd.concat([pd.read_parquet(f) for f in glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))], ignore_index=True)
ex['date'] = pd.to_datetime(ex.date); ex = ex[ex.date <= '2014-12-31'].copy()
tr = P[P.close.notna()][['code', 'date', 'close', 'volume']]
ex = ex.sort_values('date')
m = pd.merge_asof(ex.rename(columns={'date': 'exdate'}).sort_values('exdate'), tr.rename(columns={'date': 'pdate'}).sort_values('pdate'),
                  left_on='exdate', right_on='pdate', by='code', allow_exact_matches=False)
m['same'] = np.isclose(m.prev_close, m.close, atol=0.006)
res['a_exright_prev_close'] = {'events': len(m), 'no_prior_row': int(m.close.isna().sum()), 'equal': int(m.same.sum()),
                               'by_year': m.groupby(m.exdate.dt.year).same.agg(['size', 'sum']).astype(int).to_dict('index'),
                               'by_source': m.groupby('source').same.agg(['size', 'sum']).astype(int).to_dict('index'),
                               'mismatch': m[~m.same & m.close.notna()][['exdate', 'code', 'prev_close', 'pdate', 'close', 'source']].astype(str).values.tolist()[:40]}

# (b)
pe = pd.concat([pd.read_parquet(f) for f in glob.glob(str(RAW / 'tsd_extra/per_tpex_early/*/*.parquet'))], ignore_index=True)
pe['date'] = pd.to_datetime(pe.date); pe = pe.drop(columns=['close'])
pe = pe.merge(P[['date', 'code', 'close', 'volume']], on=['date', 'code'], how='left')
res['b_per_rows'] = {'per_rows': len(pe), 'per_rows_without_daily_row': int(pe.close.isna().sum() - pe[pe.volume.eq(0)].shape[0])}
pe = pe.sort_values(['code', 'date'])
pe['per'] = pe.per.astype(float).round(2)
g = pe.groupby('code')
pe['per_prev'] = g.per.shift(); pe['close_prev'] = g.close.shift(); pe['fsq_prev'] = g.fs_quarter.shift(); pe['dy_prev'] = g.dividend_year.shift()
q = pe[(pe.per > 5) & pe.per_prev.gt(5) & pe.close.notna() & pe.close_prev.notna() & (pe.fs_quarter.fillna('') == pe.fsq_prev.fillna(''))].copy()
q['r_close'] = q.close / q.close_prev; q['r_per'] = q.per / q.per_prev
# per 四捨五入到 0.01 → 容許誤差
tol = 0.006 / q.per_prev + 0.006 / q.per
q['ok'] = (q.r_close - q.r_per).abs() <= tol * q.r_close + 1e-9
res['b_per_ratio'] = {'pairs': len(q), 'ok': int(q.ok.sum()), 'ok_pct': round(float(q.ok.mean() * 100), 3),
                      'bad_by_year': q[~q.ok].date.dt.year.value_counts().sort_index().to_dict()}
bad = q[~q.ok]
# 對不上的列，再看是否 EPS 換季（per 斷層）造成：同日 close 變動小、per 變動大
res['b_bad_sample'] = bad[['date', 'code', 'close_prev', 'close', 'per_prev', 'per', 'fs_quarter']].head(20).astype(str).values.tolist()

# (c)
fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares'])
                for f in sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_20*.csv.gz')))
                if '2007' <= Path(f).name[16:20] <= '2014'], ignore_index=True)
fh = fh[fh.market == 'tpex'].rename(columns={'stock_id': 'code'}); fh['date'] = pd.to_datetime(fh.date)
fm = fh.merge(P[['date', 'code', 'shares', 'close']], on=['date', 'code'], how='left')
fm['same'] = np.isclose(fm.issued_shares.astype(float), fm.shares, rtol=0, atol=0.5)
inp = fm[fm.date >= '2007-07-02']
res['c_shares'] = {'fh_rows_2007H2_2014': len(inp), 'no_daily_row': int(inp.shares.isna().sum()), 'equal': int(inp.same.sum()),
                   'by_year': inp.groupby(inp.date.dt.year).same.agg(['size', 'sum']).astype(int).to_dict('index'),
                   'no_row_sample': inp[inp.shares.isna()][['date', 'code']].astype(str).values.tolist()[:20],
                   'mismatch_sample': inp[~inp.same & inp.shares.notna()][['date', 'code', 'issued_shares', 'shares']].astype(str).values.tolist()[:20]}
# 日 K 有、qfii 月表沒有（同月底日）：看名單是否一致（qfii 表含所有上櫃股票）
ends = sorted(inp.date.unique())
pm = P[P.date.isin(ends) & P.code.str.fullmatch(r'\d{4}')]
fk = set(zip(inp.date, inp.code)); pk = set(zip(pm.date, pm.code))
res['c_universe'] = {'month_ends': len(ends), 'daily_4digit_not_in_qfii': len(pk - fk), 'qfii_not_in_daily': len(fk - pk),
                     'daily_not_in_qfii_sample': sorted(str(x[0].date()) + ' ' + x[1] for x in pk - fk)[:15]}

# (d)
mg = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'm_buy', 'm_sell', 's_sell', 's_buy']) for f in glob.glob(str(RAW / 'tsd_extra/margin_tpex_early/*/*.parquet'))], ignore_index=True)
mg['date'] = pd.to_datetime(mg.date)
mm = mg.merge(P[['date', 'code', 'volume']], on=['date', 'code'], how='left')
act = mm[(mm.m_buy + mm.s_sell + mm.m_sell + mm.s_buy) > 0]
res['d_margin'] = {'margin_rows': len(mg), 'margin_rows_no_daily_row': int(mm.volume.isna().sum()),
                   'active_margin_rows': len(act), 'active_but_volume0': int((act.volume == 0).sum()),
                   'mbuy_gt_volume': int((act.m_buy * 1000 > act.volume).sum()), 'msell_gt_volume': int((act.m_sell * 1000 > act.volume).sum()),
                   'ssell_gt_volume': int((act.s_sell * 1000 > act.volume).sum()),
                   'no_row_sample': mm[mm.volume.isna()][['date', 'code']].astype(str).values.tolist()[:15],
                   'viol_sample': act[(act.m_buy * 1000 > act.volume) | (act.s_sell * 1000 > act.volume) | (act.m_sell * 1000 > act.volume)][['date', 'code', 'm_buy', 'm_sell', 's_sell', 'volume']].astype(str).values.tolist()[:20]}

# (e) 抽樣表：每年度（2007、2008、2011、2014）至少 8 筆
rng = np.random.default_rng(7)
rows = []
fmx = fm[fm.shares.notna()]
mmx = act[act.volume.notna()]
for y in (2007, 2008, 2011, 2014):
    cand = m[(m.exdate.dt.year == y) & m.close.notna()]
    for r in cand.iloc[rng.choice(len(cand), min(5, len(cand)), replace=False)].itertuples() if len(cand) else []:
        rows.append({'year': y, 'date': r.pdate.date(), 'code': r.code, 'check': 'close vs otc_exright.prev_close', 'ours': r.close, 'second': r.prev_close, 'equal': bool(r.same)})
    c2 = fmx[fmx.date.dt.year == y]
    for r in c2.iloc[rng.choice(len(c2), 3, replace=False)].itertuples():
        rows.append({'year': y, 'date': r.date.date(), 'code': r.code, 'check': 'shares vs qfii issued_shares', 'ours': r.shares, 'second': r.issued_shares, 'equal': bool(r.same)})
    c3 = mmx[mmx.date.dt.year == y]
    for r in c3.iloc[rng.choice(len(c3), 3, replace=False)].itertuples():
        rows.append({'year': y, 'date': r.date.date(), 'code': r.code, 'check': 'volume >= (m_buy, m_sell, s_sell)*1000', 'ours': r.volume,
                     'second': max(r.m_buy, r.m_sell, r.s_sell) * 1000, 'equal': bool(r.volume >= max(r.m_buy, r.m_sell, r.s_sell) * 1000)})
S = pd.DataFrame(rows); S.to_csv(OUT / 'sample_m04.csv', index=False)
res['e_sample'] = {'n': len(S), 'by_year': S.groupby('year').equal.agg(['size', 'sum']).astype(int).to_dict('index')}
(OUT / 'out_m04.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps(res, ensure_ascii=False, default=str)[:8000])
