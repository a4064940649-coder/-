# -*- coding: utf-8 -*-
"""MON-49 第 6 項：疑點 1（個股層級缺列）、疑點 2（src 3 Yahoo 價格尺度）量化，只描述不修。
執行：python3 -I -B agents/data_monitor/mon49/mon49_doubts.py > agents/data_monitor/mon49/doubts_stdout.txt
不 import data_panel/scripts_v2。"""
import sys
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon49')
from mon49_lib import *  # noqa

pr = lambda *a: print(*a, flush=True)
B = panel(2, ['close_raw', 'ret', 'flag', 'src', 'open'])
C = B['close_raw']; cols = set(C.columns); idx = C.index
T = tsd('2015-01', '2026-12')
Tt = T[(T['market'] == 'twse') & T['close'].notna() & (T['volume'] > 0) & T['code'].isin(cols) & (T['date'] <= idx[-1])].copy()

# ---------------- 疑點 1 ----------------
pr('=== 疑點 1：tsd 上市有成交、v2 欄位內無收盤 ===')
Tt['in_idx'] = Tt['date'].isin(idx)
pr('  tsd 有成交但日期不在 v2 列（應為 0）', int((~Tt['in_idx']).sum()))
cn = C.stack().dropna()
have = set(cn.index)
Tt['v2_has'] = [(d, c) in have for d, c in zip(Tt['date'], Tt['code'])]
miss = Tt[~Tt['v2_has']][['date', 'code', 'close', 'volume', 'amount']].sort_values(['date', 'code'])
pr('  缺格數', len(miss), '；檔數', miss['code'].nunique())
dm = pd.read_csv(ROOT / 'agents/data_monitor/data07/v2_stock_level_missing_vs_tsd.csv.gz', dtype={'code': str})
pr('  DATA-07 清單列數', len(dm), '欄', list(dm.columns))
dm['date'] = pd.to_datetime(dm['date'])
k1 = set(zip(miss['date'], miss['code'])); k2 = set(zip(dm['date'], dm['code']))
pr('  與 DATA-07 清單：我有它無', len(k1 - k2), '；它有我無', len(k2 - k1))
miss['y'] = miss['date'].dt.year
pr('  依年', miss.groupby('y').size().to_dict())
tot = Tt.groupby(Tt['date'].dt.year).size()
pr('  依年占 tsd 有成交格比例(%)', {int(y): round(100 * n / tot[y], 2) for y, n in miss.groupby('y').size().items()})
seg = pd.cut(miss['date'], [pd.Timestamp('2014-12-31'), pd.Timestamp('2019-05-16'), pd.Timestamp('2024-02-14'), pd.Timestamp('2025-09-23'), pd.Timestamp('2026-12-31')],
             labels=['2015-01～2019-05-16', '2019-05-17～2024-02-14', '2024-02-15～2025-09-23', '2025-09-24～'])
pr('  依段', miss.groupby(seg, observed=False).size().to_dict())
dr = miss['code'].isin(['9103', '9105', '9110', '9136'])
pr('  其中存託憑證 4 檔', int(dr.sum()), '；非存託憑證', int((~dr).sum()), '檔數', miss.loc[~dr, 'code'].nunique())
pc = miss.groupby('code').size().sort_values(ascending=False)
pr('  前 15 檔', pc.head(15).to_dict())
pr('  每檔缺格數分布：1 格', int((pc == 1).sum()), '；2～5', int(((pc >= 2) & (pc <= 5)).sum()), '；6～20', int(((pc >= 6) & (pc <= 20)).sum()), '；>20', int((pc > 20).sum()))
pr('  缺格成交值合計（億元）', round(miss['amount'].sum() / 1e8, 1), '；占同期 tsd 有成交格成交值', round(100 * miss['amount'].sum() / Tt['amount'].sum(), 3), '%')
# 單日缺很多檔的日子（像市場層級缺漏）
pd_ = miss.groupby('date').size().sort_values(ascending=False)
pr('  單日缺最多前 10 日', {str(d.date()): int(n) for d, n in pd_.head(10).items()})
# 影響：缺格後的報酬多為 flag 4 跨洞
F = B['flag']
f4 = F.stack().dropna(); f4 = f4[f4 == 4]
pr('  v2 2015 起 flag 4 格數', int((f4.index.get_level_values(0) >= pd.Timestamp('2015-01-01')).sum()), '；依年', pd.Series(f4.index.get_level_values(0).year).value_counts().sort_index().to_dict())
# 每檔洞的段數（連續缺格段）
mpos = pd.Series(np.arange(len(idx)), index=idx)
miss = miss.sort_values(['code', 'date']).copy()
miss['p'] = miss['date'].map(mpos)
miss['run'] = (miss.groupby('code')['p'].diff() != 1).cumsum()
runs = miss.groupby(['code', 'run']).agg(start=('date', 'min'), end=('date', 'max'), n=('p', 'size')).reset_index()
pr('  連續缺格段數', len(runs), '；段長中位', float(runs['n'].median()), '；最長段', runs.sort_values('n').tail(5)[['code', 'start', 'end', 'n']].astype(str).values.tolist())
runs.to_csv(OUT / 'doubt1_missing_runs.csv', index=False)
# 2015 前：asoul 2007～2014 同樣檢查
aso = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'close', 'volume'])
aso['date'] = pd.to_datetime(aso['date'])
aso = aso[aso['close'].notna() & (aso['volume'] > 0) & aso['code'].isin(cols) & (aso['date'] < pd.Timestamp('2015-01-01'))]
am = aso[[(d, c) not in have for d, c in zip(aso['date'], aso['code'])]]
pr('  附：asoul 2007～2014 有成交、v2 無收盤', len(am), '格', am['code'].nunique(), '檔；依年', am.groupby(am['date'].dt.year).size().to_dict())

# ---------------- 疑點 2 ----------------
pr('\n=== 疑點 2：src 3（Yahoo）價格尺度 ===')
S = B['src']
s3 = S.stack().dropna(); s3 = s3[s3 == 3]
pr('  src 3 格數', len(s3), '；日期範圍', str(s3.index.get_level_values(0).min().date()), str(s3.index.get_level_values(0).max().date()))
tsdi = T[T['market'] == 'twse'].set_index(['date', 'code'])
v = C.stack().dropna().reindex(s3.index)
t = tsdi['close'].reindex(s3.index)
r = (v / t)
ok = r.notna()
pr('  有 tsd 收盤可比', int(ok.sum()))
dev = (r - 1).abs()
pr('  |v2/官方−1|：≤0.5%', int((dev <= 0.005).sum()), '；0.5～2%', int(((dev > 0.005) & (dev <= 0.02)).sum()), '；2～10%', int(((dev > 0.02) & (dev <= 0.10)).sum()), '；>10%', int((dev > 0.10).sum()))
df = pd.DataFrame({'ratio': r[ok]}); df['code'] = df.index.get_level_values(1); df['date'] = df.index.get_level_values(0)
g = df.groupby('code')['ratio'].agg(['median', 'min', 'max', 'size'])
g['med_dev'] = (g['median'] - 1).abs()
pr('  檔數', len(g), '；中位比值偏離 >2% 的檔（整段尺度不同）', int((g['med_dev'] > 0.02).sum()), '；>0.5%', int((g['med_dev'] > 0.005).sum()))
scale = g[g['med_dev'] > 0.02].sort_values('med_dev', ascending=False)
pr('  尺度不同檔（中位比值）', {c: round(x, 4) for c, x in scale['median'].items()})
cells_scale = df[df['code'].isin(scale.index)]
pr('  這些檔的 src 3 格數', len(cells_scale), '（占 src 3', round(100 * len(cells_scale) / len(df), 2), '%）')
# 比值在段內是否會變（事後調整尺度通常於事件日跳一階）
g['spread'] = g['max'] / g['min'] - 1
pr('  段內比值變動 >2% 的檔', int((g['spread'] > 0.02).sum()), sorted(g.index[g['spread'] > 0.02])[:40])
g.to_csv(OUT / 'doubt2_src3_scale_by_code.csv')
for c in ['2911', '3308']:
    x = df[df['code'] == c].sort_values('date')
    jumps = x[(x['ratio'].pct_change().abs() > 0.01)]
    pr(f'   {c}：src3 {len(x)} 格，比值 {x["ratio"].iloc[0]:.4f}（{x["date"].iloc[0].date()}）→ {x["ratio"].iloc[-1]:.4f}（{x["date"].iloc[-1].date()}），跳動日 {[(str(d.date()), round(v, 4)) for d, v in zip(jumps["date"], jumps["ratio"])][:6]}')
# 對報酬的影響：src 3 期間 v2 單日 ret 對官方單日 ret（tsd 收盤，前一官方收盤＋事件 F）
EX = exright(); RD = reduce_ev()
ev = pd.concat([EX[['date', 'code', 'prev_close', 'ref_price']], RD[['date', 'code', 'prev_close', 'ref_price']]])
ev = ev[(ev['ref_price'] > 0) & (ev['prev_close'] > 0)]
ev['F'] = ev['prev_close'] / ev['ref_price']
evF = ev.groupby(['date', 'code'])['F'].prod()
R = B['ret']; Fl = B['flag']
# 大偏離格（>10%、2～10%）分布
big = df[(df['ratio'] - 1).abs() > 0.10]
pr('  >10% 格：檔數', big['code'].nunique(), '；日期範圍', str(big['date'].min().date()), str(big['date'].max().date()),
   '；依月', big.groupby(big['date'].dt.to_period('M')).size().astype(int).to_dict())
pr('   檔別', big.groupby('code').size().sort_values(ascending=False).to_dict())
mid = df[((df['ratio'] - 1).abs() > 0.02) & ((df['ratio'] - 1).abs() <= 0.10)]
pr('  2～10% 格：檔數', mid['code'].nunique(), '；依月（前 8）', mid.groupby(mid['date'].dt.to_period('M')).size().sort_values(ascending=False).head(8).astype(int).to_dict())
first_seg = df[df['date'] <= pd.Timestamp('2024-03-31')]
pr('  2024-02-15～03-31 子段：|偏離|>2% 格', int(((first_seg['ratio'] - 1).abs() > 0.02).sum()), '／', len(first_seg), '；之後', int(((df.loc[df['date'] > pd.Timestamp('2024-03-31'), 'ratio'] - 1).abs() > 0.02).sum()), '／', int((df['date'] > pd.Timestamp('2024-03-31')).sum()))
# 向量化：每格前一觀測（v2 本身）、官方前收（tsd 在 v2 前一觀測日的收盤）
Cv = C.to_numpy(); n_, m_ = Cv.shape
prev_idx = np.full((n_, m_), -1)
last = np.full(m_, -1)
for i in range(n_):
    prev_idx[i] = last
    last = np.where(~np.isnan(Cv[i]), i, last)
TC = tsdi['close'].unstack().reindex(index=idx, columns=C.columns).to_numpy()
FEV = evF.unstack().reindex(index=idx, columns=C.columns).fillna(1.0).to_numpy() if len(evF) else np.ones((n_, m_))
Sv = S.to_numpy(); Rv = R.to_numpy(); Flv = Fl.to_numpy()
ii, jj = np.where(Sv == 3)
pi = prev_idx[ii, jj]
ok_ = pi >= 0
ii, jj, pi = ii[ok_], jj[ok_], pi[ok_]
r_off = TC[ii, jj] / TC[pi, jj] * FEV[ii, jj] - 1
E = pd.DataFrame({'code': C.columns[jj], 'date': idx[ii], 'prev': idx[pi], 'ret_v2': Rv[ii, jj], 'flag_v2': Flv[ii, jj], 'ret_official': r_off, 'event': FEV[ii, jj] != 1.0})
E['ad'] = (E['ret_v2'] - E['ret_official']).abs()
e = E[E['ret_v2'].notna() & E['ret_official'].notna()]
pr(f'  src 3 期間單日報酬 v2 對官方：{len(e)} 格，中位絕對差 {e["ad"].median()*100:.3f}pp，>0.5pp {int((e["ad"] > 0.005).sum())}（{(e["ad"] > 0.005).mean()*100:.2f}%），'
   f'>2pp {int((e["ad"] > 0.02).sum())}，>5pp {int((e["ad"] > 0.05).sum())}，最大 {e["ad"].max()*100:.1f}pp')
ee = e[e['event']]
pr(f'  其中除權息／減資日 {len(ee)} 格：中位絕對差 {ee["ad"].median()*100:.3f}pp，>2pp {int((ee["ad"] > 0.02).sum())}，>5pp {int((ee["ad"] > 0.05).sum())}')
pr('   事件日差最大前 10', ee.sort_values('ad', ascending=False).head(10)[['code', 'date', 'ret_v2', 'ret_official', 'flag_v2']].astype(str).values.tolist())
sc = e[e['code'].isin(scale.index)]
pr(f'  尺度不同檔的單日報酬：{len(sc)} 格，中位絕對差 {sc["ad"].median()*100:.3f}pp，>2pp {int((sc["ad"] > 0.02).sum())}')
# 累積：src 3 整段每檔 v2 adj 報酬 vs 官方（只用兩端都有的檔）
pr('  每檔 src 3 段單日報酬連乘 vs 官方連乘（同格集合）：')
agg = e.groupby('code').apply(lambda x: pd.Series({'v2': np.prod(1 + x['ret_v2']) - 1, 'off': np.prod(1 + x['ret_official']) - 1, 'n': len(x)}), include_groups=False)
agg['diff'] = agg['v2'] - agg['off']
pr(f'   檔數 {len(agg)}，|差| 中位 {agg["diff"].abs().median()*100:.2f}pp，>5pp {int((agg["diff"].abs() > 0.05).sum())} 檔，>20pp {int((agg["diff"].abs() > 0.20).sum())} 檔')
pr('   差最大 10 檔', agg.reindex(agg['diff'].abs().sort_values(ascending=False).index).head(10).round(4).reset_index().values.tolist())
agg.to_csv(OUT / 'doubt2_src3_compound_vs_official.csv')
E.to_csv(OUT / 'doubt2_src3_daily_vs_official.csv.gz', index=False)
