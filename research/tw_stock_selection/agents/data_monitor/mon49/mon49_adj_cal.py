# -*- coding: utf-8 -*-
"""MON-49 第 4、5 項：adj 重算與比值常數、區間報酬；市場層級日曆。
執行：python3 -I -B agents/data_monitor/mon49/mon49_adj_cal.py > agents/data_monitor/mon49/adj_cal_stdout.txt
不 import data_panel/scripts_v2。"""
import sys
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon49')
from mon49_lib import *  # noqa

pr = lambda *a: print(*a, flush=True)
A = panel(1, ['close_raw', 'ret', 'adj']); B = panel(2, ['close_raw', 'ret', 'adj', 'flag'])

# ---------------- 4. adj ----------------
pr('=== 4. adj ===')
mine = (1 + B['ret'].fillna(0)).cumprod().where(B['close_raw'].notna())
a, b = mine.to_numpy(), B['adj'].to_numpy()
same = (a == b) | (np.isnan(a) & np.isnan(b))
pr('  我用 v2 ret 依原式重算 adj 與 v2 adj：逐格相同', int(same.sum()), '／', same.size, '；最大相對差', float(np.nanmax(np.abs(a / b - 1))))
mine1 = (1 + A['ret'].fillna(0)).cumprod().where(A['close_raw'].notna())
a1 = mine1.to_numpy(); b1 = A['adj'].to_numpy()
pr('  同式套原檔 ret 與原檔 adj：最大相對差', float(np.nanmax(np.abs(a1 / b1 - 1))), '（確認原式）')
common = A['adj'].index.drop(pd.Timestamp('2018-01-13'))
X1 = A['adj'].loc[common]; X2 = B['adj'].loc[common]
ratio = X2 / X1
n1, n2 = X1.notna(), X2.notna()
pr('  共同列', len(common), '；非空位置不同的格', int((n1 != n2).sum().sum()))
both = n1 & n2
diff = both & (X1 != X2)
rr = (ratio - 1).abs()
mat = both & (rr > 1e-9)
flo = diff & (rr <= 1e-12)
mid = diff & (rr > 1e-12) & (rr <= 1e-9)
pre = common < pd.Timestamp('2018-01-13')
pr('  2018-01-13 前格（兩邊有值）', int(both.loc[pre].sum().sum()), '，不同', int(diff.loc[pre].sum().sum()))
pr('  之後：不同', int(diff.loc[~pre].sum().sum()), '；只差浮點 ≤1e-12', int(flo.sum().sum()), '；1e-12～1e-9', int(mid.sum().sum()), '；實質 >1e-9', int(mat.sum().sum()))
mc = sorted(mat.columns[mat.any()])
pr('  實質不同檔數', len(mc), mc)
# 每檔最後更正點：v1、v2 ret 實質不同的最後一天（共同列），或 v2 新增列（缺口）中 adj 之後
R1 = A['ret'].loc[common]; R2 = B['ret'].loc[common]
FAKE_CODES = set(A['close_raw'].columns[A['close_raw'].loc['2018-01-13'].notna()])
rows = []
for c in mc:
    rd = ((R1[c].fillna(0) - R2[c].fillna(0)).abs() > 1e-12)
    chg_dates = list(R1.index[rd])
    if c in FAKE_CODES:
        chg_dates.append(pd.Timestamp('2018-01-15'))   # 假列刪除：更正點＝假列後第一個共同列
    # 缺口列（v2 獨有）也可能改變之後比值
    last = max(chg_dates) if chg_dates else None
    seg = ratio[c].loc[ratio.index >= last].dropna() if last is not None else ratio[c].dropna()
    spread = float(seg.max() / seg.min() - 1) if len(seg) else np.nan
    first_mat = mat[c].idxmax()
    rows.append([c, str(first_mat.date()), str(last.date()) if last is not None else None, len(chg_dates), int(mat[c].sum()), float(seg.iloc[0]) if len(seg) else np.nan, spread,
                 int(both[c].loc[ratio.index >= last].sum()) if last is not None else 0])
M = pd.DataFrame(rows, columns=['code', 'first_material', 'last_ret_change', 'n_ret_change_dates', 'material_cells', 'ratio_after_last', 'rel_spread_after_last', 'cells_after_last'])
M.to_csv(OUT / 'adj_material_codes.csv', index=False)
pr('  最後更正點後比值相對離散 最大', float(M['rel_spread_after_last'].max()), '；比值範圍', float(M['ratio_after_last'].min()), float(M['ratio_after_last'].max()))
pr('  最後更正日分布', M['last_ret_change'].value_counts().to_dict())
pr('  實質格總數（逐檔加總）', int(M['material_cells'].sum()))
pr(M[M['last_ret_change'] != '2018-01-15'].to_string(index=False))
pr('  2018 組比值範圍', float(M[M['last_ret_change'] == '2018-01-15']['ratio_after_last'].min()), float(M[M['last_ret_change'] == '2018-01-15']['ratio_after_last'].max()))
# 為何 9110 不在名單
pr('  9110 是否實質不同', '9110' in mc, '；9110 ratio 2018-01-15 後最大偏離', float(rr['9110'].loc['2018-01-15':].max()))
# 2018 假列實質名單 vs 假列 46 檔
codes13 = A['close_raw'].columns[A['close_raw'].loc['2018-01-13'].notna()]
pr('  2018 假列 46 檔中實質不同', len(set(mc) & set(codes13)), '；不在名單的假列檔', sorted(set(codes13) - set(mc)))
pr('  非假列實質檔', sorted(set(mc) - set(codes13)))

# 區間報酬：隨機 30,000 個 (檔, t0<t1) 共同列區間
rng = np.random.default_rng(49)
cols = list(X1.columns)
res = {'無更正點': [0, 0, 0.0], '含更正點': [0, 0, 0.0]}
corr = {c: set() for c in cols}
for c in cols:
    rd = ((R1[c].fillna(0) - R2[c].fillna(0)).abs() > 1e-12)
    corr[c] = set(R1.index[rd]) | ({pd.Timestamp('2018-01-15')} if c in FAKE_CODES else set())
    # 缺口跨越：v2 有缺口列、v1 沒有；更正點以「缺口後第一觀測」之 ret 差表示，已含在 rd
idx = X1.index
samples = []
for _ in range(30000):
    c = cols[rng.integers(len(cols))]
    s = both[c]
    pos = np.flatnonzero(s.to_numpy())
    if len(pos) < 2:
        continue
    i, j = sorted(rng.choice(pos, 2, replace=False))
    t0, t1 = idx[i], idx[j]
    r1 = X1.iat[j, X1.columns.get_loc(c)] / X1.iat[i, X1.columns.get_loc(c)]
    r2 = X2.iat[j, X2.columns.get_loc(c)] / X2.iat[i, X2.columns.get_loc(c)]
    has = any(t0 < d <= t1 for d in corr[c])
    k = '含更正點' if has else '無更正點'
    res[k][0] += 1
    rel = abs(r2 / r1 - 1)
    res[k][1] += int(rel > 1e-9)
    res[k][2] = max(res[k][2], rel)
    samples.append([c, str(t0.date()), str(t1.date()), r1 - 1, r2 - 1, has, rel])
pd.DataFrame(samples, columns=['code', 't0', 't1', 'ret_v1', 'ret_v2', 'contains_correction', 'rel_diff']).to_csv(OUT / 'adj_interval_samples.csv.gz', index=False)
for k, v in res.items():
    pr(f'  區間 {k}：{v[0]} 個，相對差 >1e-9 {v[1]} 個，最大相對差 {v[2]:.3e}')
# 跨缺口區間（t0≤2023-12-29、t1≥2024-02-15）全檔
t0, t1 = pd.Timestamp('2023-12-29'), pd.Timestamp('2024-03-29')
ok = X1.loc[t0].notna() & X1.loc[t1].notna() & X2.loc[t0].notna() & X2.loc[t1].notna()
g1 = X1.loc[t1, ok] / X1.loc[t0, ok]; g2 = X2.loc[t1, ok] / X2.loc[t0, ok]
dd = (g2 / g1 - 1).abs()
pr(f'  跨缺口 2023-12-29→2024-03-29 全檔 {int(ok.sum())}：相對差 >1e-9 {int((dd > 1e-9).sum())} 檔 {sorted(dd.index[dd > 1e-9])}，最大 {dd.max():.4f}')

# ---------------- 5. 日曆 ----------------
pr('\n=== 5. 市場層級日曆（不用 0050） ===')
tx = pd.read_csv(ROOT / 'agents/integrate_o6/data/taiex_twii.csv', usecols=['date', 'close'])
txd = pd.DatetimeIndex(pd.to_datetime(tx['date']).unique())
aso = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'close', 'volume'])
aso['date'] = pd.to_datetime(aso['date'])
asn = aso[aso['close'].notna()].groupby('date').size()
J = joeyc(); jn = J[J['close'].notna()].groupby('date').size()
T = tsd('2015-01', '2026-12', cols=('date', 'code', 'market', 'close'))
tn = T[(T['market'] == 'twse') & T['close'].notna()].groupby('date').size()
lo, hi = pd.Timestamp('2004-01-02'), pd.Timestamp('2026-10-22')
cal = (set(txd[(txd >= lo) & (txd < pd.Timestamp('2007-01-01'))])
       | set(asn.index[(asn.index < pd.Timestamp('2014-01-01'))])
       | set(jn.index[(jn.index >= pd.Timestamp('2014-01-01'))]))
cal = pd.DatetimeIndex(sorted(d for d in cal if lo <= d <= hi))
v2 = B['close_raw'].index
pr('  我的日曆（2004～06 加權指數；2007～2013 asoul；2014 起 joeyc MI_INDEX，與 tsd 不同上游）', len(cal), '天；v2 列', len(v2))
pr('  缺漏（日曆有 v2 無）', [str(d.date()) for d in cal.difference(v2)], '；多餘（v2 有日曆無）', [str(d.date()) for d in v2.difference(cal)])
pr('  v2 遞增', bool(v2.is_monotonic_increasing), '；重複', int(v2.duplicated().sum()), '；每列至少一檔有收盤', bool(B['close_raw'].notna().any(axis=1).all()),
   '；每列有收盤檔數最少', int(B['close_raw'].notna().sum(axis=1).min()), str(B['close_raw'].notna().sum(axis=1).idxmin().date()))
# 交叉：各來源在重疊期的差
def cmpset(n1, s1, n2, s2, a, b):
    s1 = {d for d in s1 if a <= d <= b}; s2 = {d for d in s2 if a <= d <= b}
    pr(f'   {n1} vs {n2}（{a.date()}～{b.date()}）：{n1} 獨有 {[str(d.date()) for d in sorted(s1 - s2)][:10]}，{n2} 獨有 {[str(d.date()) for d in sorted(s2 - s1)][:10]}')
cmpset('joeyc', set(jn.index), 'tsd上市', set(tn.index), pd.Timestamp('2015-01-05'), hi)
cmpset('joeyc', set(jn.index), 'asoul', set(asn.index), pd.Timestamp('2014-01-01'), pd.Timestamp('2015-06-30'))
cmpset('加權指數', set(txd), 'v2', set(v2), lo, hi)
cmpset('加權指數', set(txd), 'asoul', set(asn.index), pd.Timestamp('2007-01-01'), pd.Timestamp('2013-12-31'))
pr('  日曆各來源單日最少檔數：asoul', int(asn.min()), '；joeyc', int(jn[jn.index >= '2014-01-01'].min()), '；tsd 上市', int(tn.min()))
for d in ['2017-08-03', '2018-07-12', '2018-01-13', '2026-09-20']:
    d = pd.Timestamp(d)
    pr(f'   {d.date()}：v2 {d in v2}、v1 {d in A["close_raw"].index}、加權指數 {d in txd}、joeyc {int(jn.get(d, 0))} 檔、tsd {int(tn.get(d, 0))} 檔、v2 有收盤 {int(B["close_raw"].loc[d].notna().sum()) if d in v2 else 0}')
sat = v2[v2.dayofweek == 5]; sun = v2[v2.dayofweek == 6]
pr('  v2 週六列', len(sat), '；週日列', len(sun))
rows = []
for d in sat:
    rows.append([str(d.date()), d in txd, int(asn.get(d, 0)), int(jn.get(d, 0)), int(tn.get(d, 0)), int(B['close_raw'].loc[d].notna().sum())])
S = pd.DataFrame(rows, columns=['date', 'taiex', 'asoul_n', 'joeyc_n', 'tsd_twse_n', 'v2_n'])
S.to_csv(OUT / 'saturday_rows.csv', index=False)
pr(S.to_string(index=False))
pr('  週六列：加權指數有', int(S['taiex'].sum()), '；任一全市場來源 ≥100 檔', int(((S[['asoul_n', 'joeyc_n', 'tsd_twse_n']].max(axis=1)) >= 100).sum()))
