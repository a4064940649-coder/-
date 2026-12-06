#!/usr/bin/env python3
"""MON-34：前視檢查。E：上傳時戳→訊號日、對照 o_pead avail_dates（A＝本益比檔財報季標記切換日）、最早文件類別、重編；
T／F／V：抽交易核對訊號日當日原始法人／股本快照／本益比。另核對漲停不買 3 筆、0050 閒置。python3 -I -B m04_lookahead.py"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import mlib as M
RAW = M.RAW; AG = M.AG
out = {}
P = M.load_price(); U, _ = M.universe(P); ev = M.events(P); SE, KE = M.sig_E(P, U, ev)
IDX = P['IDX']
tr = pd.read_csv(HERE.parent / 'trades_main.csv.gz', dtype={'code': str}, parse_dates=['sig_date', 'ent_date', 'exit_date'])
# ---- E：每筆 E_M40 交易的事件
fd = pd.concat([pd.read_parquet(x, columns=['code', 'year', 'season', 'doc_type', 'uploaded_at']) for x in sorted(glob.glob(str(RAW / 'tsd_extra/filing_dates/*/*.parquet')))])
fd['code'] = fd['code'].astype(str); fdc = fd[~fd['doc_type'].astype(str).str.contains('英文')]
first = fdc.sort_values('uploaded_at').groupby(['code', 'year', 'season']).head(1)
restated = fd[fd['doc_type'].astype(str).str.contains('重編')].groupby(['code', 'year', 'season']).size().rename('n_restate').reset_index()
evs = ev[U[ev['s'].values, ev['j'].values] & (ev['eps_s'] > 0) & (ev['sue'] >= 0.005) & (ev['ear'] > 0)].copy()
evs['sig_date'] = IDX[evs['s'].values]
e40 = tr[tr.cell == 'E_M40'].merge(evs[['code', 'sig_date', 'y', 'q', 'uploaded_at', 'doc_type', 'eps_s', 'eps4', 'sue']], on=['code', 'sig_date'], how='left')
out['E_trades_matched_to_event'] = f"{int(e40['y'].notna().sum())}/{len(e40)}"
e40['upl_date'] = pd.to_datetime(e40['uploaded_at']).dt.normalize()
e40['s_after_upload_td'] = [int(np.searchsorted(IDX.values, s.to_datetime64()) - np.searchsorted(IDX.values, u.to_datetime64(), 'right') + 1) for s, u in zip(e40['sig_date'], e40['upl_date'])]
out['E_sig_minus_upload_tradingdays'] = e40['s_after_upload_td'].value_counts().to_dict()
out['E_earliest_doctype'] = e40['doc_type'].value_counts().to_dict()
av = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention/data/avail_dates.parquet')[['code', 'y', 'q', 'A', 'A_method']]
av['code'] = av['code'].astype(str)
m = e40.merge(av, on=['code', 'y', 'q'], how='left')
m['d_td'] = [np.searchsorted(IDX.values, s.to_datetime64()) - np.searchsorted(IDX.values, a.to_datetime64()) if pd.notna(a) else np.nan for s, a in zip(m['sig_date'], m['A'])]
out['E_sig_vs_opeadA_tradingdays'] = m['d_td'].value_counts(dropna=False).sort_index().to_dict()
out['E_sig_vs_opeadA_fsq_only'] = m[m.A_method == 'fsq']['d_td'].value_counts().sort_index().to_dict()
mr = e40.merge(restated, left_on=['code', 'y', 'q'], right_on=['code', 'year', 'season'], how='left')
out['E_M40_trades_with_restated_doc'] = int(mr['n_restate'].notna().sum())
# 重編事件的 EPS 與上傳時點
out['E_M40_restated_list'] = mr[mr['n_restate'].notna()][['code', 'y', 'q', 'sig_date', 'eps_s', 'eps4', 'ret']].astype(str).values.tolist()
# 全部事件中「最早上傳」不是合併／個體財報本身的件數
out['all_events_earliest_doctype'] = ev['doc_type'].value_counts().to_dict()
samp = m.sample(12, random_state=34)[['code', 'y', 'q', 'uploaded_at', 'doc_type', 'sig_date', 'A', 'A_method', 'd_td', 'eps_s', 'eps4', 'sue']]
samp.to_csv(HERE / 'out_m04_E_sample.csv', index=False)
print(samp.to_string())
# ---- T：抽 10 筆 T_S5 交易，原始 inst 檔核對訊號日當天投信買超與 5 日比率
t5 = tr[tr.cell == 'T_S5'].sample(10, random_state=34)
rows = []
for _, r in t5.iterrows():
    y = r.sig_date.year; base = 'inst_twse' if y >= 2015 else 'inst_twse_early'
    fs = sorted(glob.glob(str(RAW / f'tsd_extra/{base}/{y}/*.parquet'))) + sorted(glob.glob(str(RAW / f'tsd_extra/{base}/{y-1}/*.parquet')))
    d = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'trust']) for f in fs]); d = d[d.code.astype(str) == r.code]
    d['date'] = pd.to_datetime(d['date']); d = d.groupby('date')['trust'].sum()
    j = P['ci'][r.code]; it = P['di'][r.sig_date]
    days = IDX[it - 4:it + 1]; tv = d.reindex(days).fillna(0)
    vol = np.nansum(np.where(P['traded'][it - 4:it + 1, j], P['VOL'][it - 4:it + 1, j], 0))
    rows.append(dict(code=r.code, sig=str(r.sig_date.date()), ent=str(r.ent_date.date()), trust_t=float(tv.iloc[-1]), nbuy5=int((tv > 0).sum()), ratio5=float(tv.sum() / vol),
                     next_day_is_entry=bool(IDX[it + 1] == r.ent_date), ok=bool(tv.iloc[-1] > 0 and (tv > 0).sum() >= 4 and tv.sum() / vol >= 0.05)))
out['T_sample'] = rows; print(pd.DataFrame(rows).to_string())
# ---- F：股本快照日嚴格早於訊號日
fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')))])
fh = fh[fh.market == 'twse']; fh['date'] = pd.to_datetime(fh['date'])
f10 = tr[tr.cell == 'F_M40'].sample(10, random_state=34); rows = []
for _, r in f10.iterrows():
    g = fh[(fh.stock_id == r.code) & (fh.date < r.sig_date)].sort_values('date').iloc[-1]
    gsame = fh[(fh.stock_id == r.code) & (fh.date == r.sig_date)]
    rows.append(dict(code=r.code, sig=str(r.sig_date.date()), snap=str(g.date.date()), shares=float(g.issued_shares), snap_on_sig_day=len(gsame) > 0))
out['F_sample'] = rows; print(pd.DataFrame(rows).to_string())
# ---- V：訊號日本益比原始值（官方檔 date＝資料日）
v10 = tr[tr.cell == 'V_M40'].sample(10, random_state=34); rows = []
for _, r in v10.iterrows():
    y = r.sig_date.year; base = 'per_twse' if y >= 2015 else 'per_twse_early'
    d = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(RAW / f'tsd_extra/{base}/{y}/*.parquet')))])
    d['date'] = pd.to_datetime(d['date']); x = d[(d.code.astype(str) == r.code) & (d.date == r.sig_date)]
    j = P['ci'][r.code]; it = P['di'][r.sig_date]
    G = P['G'][:, j]
    rows.append(dict(code=r.code, sig=str(r.sig_date.date()), per=float(x.per.iloc[0]) if len(x) else None, pbr=float(x.pbr.iloc[0]) if len(x) else None,
                     yld=float(x.yield_pct.iloc[0]) if len(x) else None, new60hi=bool(G[it] >= G[it - 59:it + 1].max() - 1e-12 and G[it - 1] < G[it - 60:it].max() - 1e-12)))
out['V_sample'] = rows; print(pd.DataFrame(rows).to_string())
# ---- 漲停開盤不買（E_M40 引擎計 3 次）
cand = np.argwhere(SE[:-1])
blk = [(str(IDX[t + 1].date()), P['COLS'][j], P['O'][t + 1, j], P['LU'][t + 1, j]) for t, j in cand if IDX[t] >= M.START and P['O'][t + 1, j] >= P['LU'][t + 1, j] - 1e-9]
e = tr[tr.cell == 'E_M40']
out['E_limup_open_cases'] = [dict(ent=a, code=c, open=float(o), limup=float(l), bought_in_E_M40=bool(((e.code == c) & (e.ent_date == a)).any()), bought_any_E=bool(((tr.code == c) & (tr.ent_date == a) & tr.cell.str.startswith('E')).any())) for a, c, o, l in blk]
print('漲停開盤', out['E_limup_open_cases'])
# ---- 0050 閒置：E_M40 平均股票比例與 0050 原始開盤缺值日
eo = pd.read_csv(M.CACHE / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')
miss = IDX[(IDX >= '2015-01-05')].difference(eo.index)
out['e50_ohlc_missing_days'] = [str(x.date()) for x in miss]
json.dump(out, open(HERE / 'out_m04_lookahead.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: v for k, v in out.items() if k not in ('T_sample', 'F_sample', 'V_sample')}, ensure_ascii=False, default=str, indent=0)[:4000])
