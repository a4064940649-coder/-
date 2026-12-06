# -*- coding: utf-8 -*-
"""MON-49 第 1～3 項：原檔未改、25 日補值、src 標記、報酬／flag 獨立重算。
執行：python3 -I -B agents/data_monitor/mon49/mon49_gap.py > agents/data_monitor/mon49/gap_stdout.txt
不 import data_panel/scripts_v2。"""
import sys, json, hashlib, subprocess
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon49')
from mon49_lib import *  # noqa

np.random.seed(49)
pr = lambda *a: print(*a, flush=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------------- 1. 原檔與 sha ----------------
pr('=== 1. 原檔未改、panel_v2.sha256 ===')
for f in sorted(P1.iterdir()):
    head = subprocess.run(['git', '-C', str(ROOT), 'show', f'HEAD:research/tw_stock_selection/data_panel/panel/{f.name}'], capture_output=True).stdout
    pr(f'  v1 {f.name:22s} 現檔 {sha(f)[:12]}  HEAD {hashlib.sha256(head).hexdigest()[:12]}  {"同" if hashlib.sha256(head).hexdigest() == sha(f) else "不同!"}')
gd = subprocess.run(['git', '-C', str(ROOT), 'diff', '--stat', 'HEAD', '--', 'research/tw_stock_selection/data_panel/panel'], capture_output=True, text=True).stdout
pr('  git diff HEAD data_panel/panel：', repr(gd))
lines = (P2 / 'panel_v2.sha256').read_text().split('\n')
bad = 0; listed = set()
for ln in lines:
    if not ln.strip():
        continue
    h, n = ln.split()
    listed.add(n)
    if sha(P2 / n) != h:
        bad += 1; pr('  sha 不符', n)
pr(f'  panel_v2.sha256 列 {len(listed)} 檔，不符 {bad}；資料夾內未列入：{sorted(set(x.name for x in P2.iterdir()) - listed - {"panel_v2.sha256"})}')

# ---------------- 2. 25 日補值 ----------------
pr('\n=== 2. 25 日補值 ===')
A = panel(1); B = panel(2)
cols = B['close_raw'].columns
gap = B['close_raw'].index[(B['close_raw'].index >= G_LO) & (B['close_raw'].index <= G_HI)]
pr('  缺口列數', len(gap), '；原檔在缺口內列數', int(((A['close_raw'].index >= G_LO) & (A['close_raw'].index <= G_HI)).sum()))
T = tsd('2023-11', '2025-10')
Tw = T[(T['market'] == 'twse')]
Tt = Tw[Tw['close'].notna() & (Tw['volume'] > 0)]
tg = Tt[Tt['date'].isin(gap) & Tt['code'].isin(cols)]
pr('  tsd 缺口內上市有成交且屬面板欄位的格數', len(tg), '檔數', tg['code'].nunique())
# 同 date/code 重複？
pr('  tsd 重複 (date,code,market)：', int(T.duplicated(['date', 'code', 'market']).sum()))
Cg = B['close_raw'].loc[gap]
filled = Cg.stack().dropna()
pr('  v2 缺口內有收盤格數', len(filled), '檔數', filled.index.get_level_values(1).nunique())
key_t = set(zip(tg['date'], tg['code'])); key_v = set(filled.index)
miss = key_t - key_v; extra = key_v - key_t
pr('  tsd 有成交但 v2 未填：', len(miss), '格，代號', sorted({c for _, c in miss}))
pr('  v2 有但 tsd 無成交：', len(extra))
# 無成交但 tsd 有 close 的列（volume==0）是否被誤填
z0 = Tw[Tw['date'].isin(gap) & Tw['code'].isin(cols) & ((Tw['volume'] <= 0) | Tw['close'].isna())]
pr('  tsd 缺口內 volume=0 或無收盤列', len(z0), '；其中 v2 有收盤', int(sum((d, c) in key_v for d, c in zip(z0['date'], z0['code']))))
tgi = tg.set_index(['date', 'code'])
res2 = {}
for fld, col in [('close_raw', 'close'), ('open', 'open'), ('high', 'high'), ('value', 'amount')]:
    v = B[fld].loc[gap].stack().dropna()
    t = tgi[col].astype(float).reindex(v.index)
    d = (v - t).abs()
    res2[fld] = (len(v), int((d == 0).sum()), float(d.max()))
    pr(f'  {fld:9s} 對 tsd：{len(v)} 格，完全相同 {int((d == 0).sum())}，最大差 {d.max()}')
# 其他欄位在缺口列：只在有收盤的格非空
for fld in ['open', 'high', 'value', 'ret', 'flag', 'src', 'adj']:
    nn = B[fld].loc[gap].notna(); cn = Cg.notna()
    pr(f'  缺口列 {fld:5s} 非空但收盤空 {int((nn & ~cn).sum().sum())}；收盤有但{fld}空 {int((~nn & cn).sum().sum())}')
# src=5 只出現在補的格
S2 = B['src']
s5 = (S2 == 5)
pr('  src=5 總格數', int(s5.sum().sum()), '；在缺口列外', int(s5.loc[~S2.index.isin(gap)].sum().sum()),
   '；缺口列中非 5 的有值格', int((S2.loc[gap].notna() & (S2.loc[gap] != 5)).sum().sum()))
pr('  原檔 src 出現 5 的格', int((A['src'] == 5).sum().sum()))

# 對第二上游（joeyc MI_INDEX，與 tsd 不同倉庫）全格比對 + 抽 40 格列出
J = joeyc()
Jg = J[J['date'].isin(gap)].drop_duplicates(['date', 'code']).set_index(['date', 'code'])
vc = B['close_raw'].loc[gap].stack().dropna(); vv = B['value'].loc[gap].stack().dropna()
jc = Jg['close'].reindex(vc.index); jv = Jg['value'].astype(float).reindex(vv.index)
pr(f'  對 joeyc MI_INDEX：收盤 有對應 {int(jc.notna().sum())}/{len(vc)}，完全相同 {int((jc == vc).sum())}，最大差 {float((jc - vc).abs().max())}')
pr(f'                    成交值 有對應 {int(jv.notna().sum())}/{len(vv)}，完全相同 {int((jv == vv).sum())}，最大相對差 {float(((jv - vv).abs() / vv).max())}')
nm = vc.index[(jc != vc) & jc.notna()]
if len(nm):
    pr('   收盤不同樣本', [(str(d.date()), c, vc[(d, c)], jc[(d, c)]) for d, c in nm[:10]])
# panel_cs
z = np.load(PCS, allow_pickle=False)
pidx = pd.DatetimeIndex(z['IDX']); pcol = list(z['COLS'])
pcsr = {}
for fld, k in [('close_raw', 'C'), ('open', 'O'), ('high', 'H'), ('value', 'AMT')]:
    df = pd.DataFrame(z[k], index=pidx, columns=pcol).loc[gap]
    v = B[fld].loc[gap].stack().dropna(); p = df.stack().dropna().reindex(v.index)
    pcsr[fld] = (int(p.notna().sum()), int((p == v).sum()))
    pr(f'  對 panel_cs {fld:9s}：兩邊都有 {int(p.notna().sum())}，相同 {int((p == v).sum())}')
# 抽 40 格列表（隨機，固定種子），三方並列
samp = vc.sample(40, random_state=49).index
rows = []
pcC = pd.DataFrame(z['C'], index=pidx, columns=pcol); pcA = pd.DataFrame(z['AMT'], index=pidx, columns=pcol)
for d, c in samp:
    rows.append([str(d.date()), c, B['close_raw'].at[d, c], tgi.at[(d, c), 'close'], Jg['close'].get((d, c), np.nan),
                 pcC.at[d, c] if c in pcC.columns else np.nan, B['value'].at[d, c], tgi.at[(d, c), 'amount'], Jg['value'].get((d, c), np.nan),
                 pcA.at[d, c] if c in pcA.columns else np.nan])
sp = pd.DataFrame(rows, columns=['date', 'code', 'v2_close', 'tsd_close', 'joeyc_close', 'pcs_close', 'v2_value', 'tsd_amount', 'joeyc_value', 'pcs_amt'])
sp['close_all_equal'] = (sp['v2_close'] == sp['tsd_close']) & (sp['v2_close'] == sp['joeyc_close']) & (sp['v2_close'] == sp['pcs_close'])
sp['value_all_equal'] = (sp['v2_value'] == sp['tsd_amount']) & (sp['v2_value'] == sp['joeyc_value']) & (sp['v2_value'] == sp['pcs_amt'])
sp.to_csv(OUT / 'gap_sample40_three_sources.csv', index=False)
pr('  抽 40 格三方（tsd／joeyc／panel_cs）收盤全同', int(sp['close_all_equal'].sum()), '／成交值全同', int(sp['value_all_equal'].sum()))

# 存託憑證 4 檔
pr('\n  存託憑證 4 檔在原檔的觀測：')
for c in ['9103', '9105', '9110', '9136']:
    s = A['close_raw'][c].dropna()
    b4 = s.index[s.index < G_LO]; af = s.index[s.index > G_HI]
    ng = int(((tg['code'] == c)).sum())
    pr(f'   {c}: 缺口前最後 {b4[-1].date() if len(b4) else None}，缺口後第一 {af[0].date() if len(af) else None}，tsd 缺口內有成交 {ng} 天，'
       f'2019-05-17～2025-09-23 原檔有值 {int(s.loc["2019-05-17":"2025-09-23"].notna().sum())}，同期 tsd 有成交 {int(((Tt["code"] == c) & (Tt["date"] <= "2025-09-23")).sum())}（tsd 只載 2023-11 起）')

# ---------------- 3. 報酬／flag ----------------
pr('\n=== 3. 報酬與 flag 獨立重算 ===')
EX = exright(); RD = reduce_ev()
ex4 = EX[EX['code'].str.fullmatch(r'[1-9]\d{3}') & (EX['ref_price'] > 0) & (EX['prev_close'] > 0)].copy()
ex4['F'] = ex4['prev_close'] / ex4['ref_price']; ex4['kind'] = 'ex'
rd4 = RD[RD['code'].str.fullmatch(r'[1-9]\d{3}') & (RD['ref_price'] > 0)].copy()
rd4['F'] = rd4['prev_close'] / rd4['ref_price']; rd4['kind'] = 'rd'
EV = pd.concat([ex4[['date', 'code', 'prev_close', 'ref_price', 'F', 'kind']], rd4[['date', 'code', 'prev_close', 'ref_price', 'F', 'kind']]])
pr('  ex4 中 F<1 或 F≥3 的列（DATA-07 會丟）缺口±1 月內：',
   ex4[(ex4['date'].between('2023-12-01', '2024-03-31')) & ((ex4['F'] < 1) | (ex4['F'] >= 3))][['date', 'code', 'prev_close', 'ref_price']].values.tolist())
C2 = B['close_raw']; R2 = B['ret']; F2 = B['flag']; O2 = B['open']
mdates = C2.index
tchg = Tw.set_index(['date', 'code'])['change']
# 以 tsd（上市）每日成交判斷個股前一個市場日是否有成交
traded_set = set(zip(Tt['date'], Tt['code']))
rows = []
for c in cols:
    s = C2[c].dropna()
    if not len(s):
        continue
    idx = s.index
    tg_dates = [d for d in idx if G_LO <= d <= G_HI]
    if not tg_dates:
        continue
    for cur in tg_dates:
        k = idx.get_loc(cur)
        if k == 0:
            rows.append([c, str(cur.date()), None, np.nan, s[cur], np.nan, '首觀測', np.nan, np.nan, R2.at[cur, c], F2.at[cur, c], np.nan]); continue
        p = idx[k - 1]; cp = s.iloc[k - 1]; cc = s[cur]
        e = EV[(EV['code'] == c) & (EV['date'] > p) & (EV['date'] <= cur)]
        chg = tchg.get((cur, c), np.nan)
        mpos = mdates.get_loc(cur) - mdates.get_loc(p)
        if len(e):
            ref = float(e['ref_price'].iloc[-1]); pc_off = float(e['prev_close'].iloc[0])
            r = cc / cp * float(np.prod(e['F'])) - 1
            kind = '減資' if (e['kind'] == 'rd').any() else '除權息'
            exp_f = 3.0 if kind == '減資' else 2.0
        else:
            ref = cc - chg; pc_off = np.nan; r = cc / cp - 1; exp_f = 0.0
            kind = '一般' if abs(ref - cp) < 1e-6 else ('前日無成交且漲跌價差0' if chg == 0 and mpos > 1 else '參考價≠前收')
        r_off = cc / (cc - chg) - 1 if np.isfinite(chg) and (cc - chg) > 0 else np.nan
        rows.append([c, str(cur.date()), str(p.date()), cp, cc, chg, kind, pc_off, r, R2.at[cur, c], F2.at[cur, c], exp_f, mpos, r_off])
G =pd.DataFrame([r + [np.nan] * (14 - len(r)) for r in rows],
                 columns=['code', 'date', 'prev_obs', 'prev_close', 'close', 'tsd_change', 'kind', 'off_prev_close', 'ret_mine', 'ret_v2', 'flag_v2', 'flag_mine', 'mkt_days', 'ret_tsd_change'])
pr('  缺口內格數', len(G), '；類型', G['kind'].value_counts().to_dict())
first = G['kind'] == '首觀測'
pr('  首觀測（上市）', G.loc[first, 'code'].tolist(), 'v2 ret 空', int(G.loc[first, 'ret_v2'].isna().sum()), 'v2 flag', G.loc[first, 'flag_v2'].tolist())
nf = G[~first]
d = (nf['ret_mine'] - nf['ret_v2']).abs()
pr('  非首觀測：ret 與我算差 >1e-12 的格', int((d > 1e-12).sum()), '；v2 ret 空', int(nf['ret_v2'].isna().sum()), '；flag 不同', int((nf['flag_mine'] != nf['flag_v2']).sum()))
pr('   不同者：', nf[(d > 1e-12) | (nf['flag_mine'] != nf['flag_v2'])][['code', 'date', 'kind', 'ret_mine', 'ret_v2', 'flag_v2', 'flag_mine']].values.tolist())
ev_rows = nf[nf['kind'].isin(['除權息', '減資'])]
pr('  事件格：')
for _, r in ev_rows.iterrows():
    pr(f"   {r['code']} {r['date']} {r['kind']} 面板前收 {r['prev_close']} 官方前收盤 {r['off_prev_close']} 收盤 {r['close']} v2 {r['ret_v2']:.6f} flag {r['flag_v2']}  tsd 漲跌價差算 {r['ret_tsd_change']:.6f}")
odd = nf[nf['kind'] == '前日無成交且漲跌價差0']
pr('  前日無成交且 tsd 漲跌價差 0：', len(odd), '格；其中前一市場日 tsd 確實無成交', int(sum(((mdates[mdates.get_loc(pd.Timestamp(r.date)) - 1], r.code) not in traded_set) for r in odd.itertuples())),
   '；期間有除權息／減資', int(sum(len(EV[(EV.code == r.code) & (EV.date > pd.Timestamp(r.prev_obs)) & (EV.date <= pd.Timestamp(r.date))]) > 0 for r in odd.itertuples())))
pr('   |R| 分布：最大', float(odd['ret_v2'].abs().max()), '中位', float(odd['ret_v2'].abs().median()))
pr('  其他「參考價≠前收」：', nf[nf['kind'] == '參考價≠前收'][['code', 'date', 'prev_close', 'close', 'tsd_change']].values.tolist())
G.to_csv(OUT / 'gap_returns_recomputed.csv', index=False)

# 44 格慣例旁證：tsd 上市 2023-11～2025-10 全部「前一市場日無成交、更早有成交」的列，漲跌價差是否一律為 0？
pr('\n  旁證：tsd 上市「前一市場日無成交」列的漲跌價差慣例（2023-11～2025-10，排除除權息／減資日）')
tw = Tt[Tt['code'].str.fullmatch(r'[1-9]\d{3}')].sort_values(['code', 'date']).copy()
mk = pd.DatetimeIndex(sorted(Tw[Tw['close'].notna()]['date'].unique()))
mpos = pd.Series(np.arange(len(mk)), index=mk)
tw['pos'] = tw['date'].map(mpos)
tw['ppos'] = tw.groupby('code')['pos'].shift(); tw['pclose'] = tw.groupby('code')['close'].shift()
evk = set(zip(EV['date'], EV['code']))
tw['ev'] = [(d, c) in evk for d, c in zip(tw['date'], tw['code'])]
gapped = tw[(tw['pos'] - tw['ppos'] > 1) & ~tw['ev']]
normal = tw[(tw['pos'] - tw['ppos'] == 1) & ~tw['ev']]
pr(f'   前日無成交列 {len(gapped)}：change==0 {int((gapped["change"] == 0).sum())}，close−change==最後收盤 {int(((gapped["close"] - gapped["change"] - gapped["pclose"]).abs() < 1e-6).sum())}，'
   f'且 close≠最後收盤 中 change==0 {int(((gapped["change"] == 0) & (gapped["close"] != gapped["pclose"])).sum())}')
pr(f'   前日有成交列 {len(normal)}：close−change==前收 {int(((normal["close"] - normal["change"] - normal["pclose"]).abs() < 1e-6).sum())}（比例 {((normal["close"] - normal["change"] - normal["pclose"]).abs() < 1e-6).mean():.4f}）')

# ---------- 缺口後第一個觀測（2024-02-15 等） ----------
pr('\n  缺口後第一個觀測（每檔）：')
A1 = A['close_raw']
rows = []
for c in cols:
    s = C2[c].dropna()
    pre = s.index[s.index <= G_HI]; aft = s.index[s.index > G_HI]
    if not len(pre) or not len(aft):
        continue
    p, cur = pre[-1], aft[0]
    if p < pd.Timestamp('2023-01-01'):
        continue
    cp, cc = s[p], s[cur]
    e = EV[(EV['code'] == c) & (EV['date'] > p) & (EV['date'] <= cur)]
    F = float(np.prod(e['F'])) if len(e) else 1.0
    hole_tw = sorted(d for d in mk if p < d < cur and (d, c) in traded_set)
    oo = O2.at[cur, c]
    k = s.index.get_loc(cur)
    srcp, srcc = S2.at[p, c], S2.at[cur, c]
    r = cc / cp * F - 1
    rule = 'R=收/前收×F−1'
    if hole_tw:
        rule = '跨洞'
    elif F == 1.0 and k >= 5 and np.isfinite(oo) and abs(oo / cp - 1) > 0.10 + 0.015:
        r = cc / oo - 1; rule = '收/開'
    # 官方單日（tsd）：當日 tsd 收盤 / tsd 前一個有成交收盤 × F − 1
    tc = Tt[(Tt['code'] == c) & (Tt['date'] == cur)]['close']
    tp = Tt[(Tt['code'] == c) & (Tt['date'] == p)]['close']
    r_off = float(tc.iloc[0]) / float(tp.iloc[0]) * F - 1 if len(tc) and len(tp) else np.nan
    rows.append([c, str(p.date()), str(cur.date()), srcp, srcc, cp, cc, F, len(hole_tw), rule, r, R2.at[cur, c], F2.at[cur, c], A['ret'].at[cur, c] if cur in A['ret'].index else np.nan,
                 A['flag'].at[cur, c] if cur in A['flag'].index else np.nan, r_off])
P = pd.DataFrame(rows, columns=['code', 'prev_obs', 'cur', 'src_prev', 'src_cur', 'prev_close', 'close', 'F', 'tsd_hole_days', 'rule', 'ret_mine', 'ret_v2', 'flag_v2', 'ret_v1', 'flag_v1', 'ret_official_tsd'])
P.to_csv(OUT / 'post_gap_first_obs.csv', index=False)
pr('  檔數', len(P), '；依日期', P['cur'].value_counts().to_dict())
pr('  我算規則分布', P['rule'].value_counts().to_dict(), '；v2 flag 分布', P['flag_v2'].value_counts().to_dict())
dd = (P['ret_mine'] - P['ret_v2']).abs()
pr('  ret 我算 vs v2 差 >1e-12：', int((dd > 1e-12).sum()), '；v2 空', int(P['ret_v2'].isna().sum()))
pr('   列：', P[(dd > 1e-12) | P['ret_v2'].isna()][['code', 'prev_obs', 'cur', 'rule', 'ret_mine', 'ret_v2', 'flag_v2', 'flag_v1']].values.tolist()[:20])
f15 = P[P['cur'] == '2024-02-15']
pr(f'  2024-02-15：{len(f15)} 格，v1 flag {f15["flag_v1"].value_counts().to_dict()}，v2 flag {f15["flag_v2"].value_counts().to_dict()}，'
   f'v1 最大|R| {f15["ret_v1"].abs().max():.4f}，v2 最大|R| {f15["ret_v2"].abs().max():.4f}')
o = f15[f15['flag_v2'] == 0]
ad = (o['ret_v2'] - o['ret_official_tsd']).abs()
pr(f'   flag0 對官方 tsd 單日：有官方 {int(ad.notna().sum())}，中位絕對差 {ad.median()*100:.3f}pp，≤0.5pp 比例 {(ad <= 0.005).mean():.4f}，最大 {ad.max()*100:.2f}pp（{o.loc[ad.idxmax(), "code"]}）')
pr('   flag≠0：', f15[f15['flag_v2'] != 0][['code', 'close', 'prev_close', 'F', 'rule', 'ret_v2', 'ret_v1', 'ret_official_tsd', 'flag_v2']].values.tolist())
pr('   2024-03-18 等跨洞：', P[P['cur'] != '2024-02-15'].groupby(['cur', 'flag_v2']).size().to_dict())
pr('   跨洞格 v2 flag 非 4/5：', int((P[P['rule'] == '跨洞']['flag_v2'].isin([4, 5]) == False).sum()))
pr('   2025-09-24 十檔：', P[P['cur'] == '2025-09-24']['code'].tolist())
# 6446
pr('   6446：', P[P['code'] == '6446'].values.tolist(), '；我（只看上市 tsd）判洞天數', P[P['code'] == '6446']['tsd_hole_days'].tolist())
x = G[G['code'] == '6446']
pr('   6446 缺口內：', x[['date', 'prev_obs', 'kind', 'ret_v2', 'flag_v2']].values.tolist()[:3])

# ---------- 2018-01-15 ----------
pr('\n  2018-01-15（假列 2018-01-13 刪除後）：')
T18 = tsd('2018-01', '2018-01'); T18 = T18[T18['market'] == 'twse'].set_index(['date', 'code'])
codes13 = A1.columns[A1.loc['2018-01-13'].notna()]
pr('  原檔 2018-01-13 有價檔數', len(codes13), '；v2 是否還有 2018-01-13 列', pd.Timestamp('2018-01-13') in C2.index)
rr = []
for c in codes13:
    s1 = A1[c].dropna(); k = s1.index.get_loc(pd.Timestamp('2018-01-13'))
    p, n = s1.index[k - 1], s1.index[k + 1]
    s2 = C2[c].dropna(); k2 = s2.index.get_loc(n); p2 = s2.index[k2 - 1]
    cp, cn = C2.at[p2, c], C2.at[n, c]
    chg = T18['change'].get((n, c), np.nan)
    e = EV[(EV['code'] == c) & (EV['date'] > p2) & (EV['date'] <= n)]
    rr.append([c, str(p.date()), str(n.date()), str(p2.date()), cp, A1.at[pd.Timestamp('2018-01-13'), c], cn, chg, abs(cn - chg - cp) < 1e-6, len(e),
               A['ret'].at[pd.Timestamp('2018-01-13'), c], A['ret'].at[n, c], A['flag'].at[n, c], cn / cp - 1, R2.at[n, c], F2.at[n, c],
               (1 + A['ret'].at[pd.Timestamp('2018-01-13'), c]) * (1 + A['ret'].at[n, c]) / (1 + R2.at[n, c])])
Q = pd.DataFrame(rr, columns=['code', 'prev_v1', 'next', 'prev_v2', 'close_prev', 'close_fake13', 'close_next', 'tsd_change', 'tsd_consistent', 'n_events',
                              'ret_v1_fake13', 'ret_v1_next', 'flag_v1_next', 'ret_mine', 'ret_v2', 'flag_v2', 'v1_over_v2_two_day'])
Q.to_csv(OUT / 'fake_row_2018.csv', index=False)
pr('  前收日（v2）', Q['prev_v2'].value_counts().to_dict(), '；下一觀測日', Q['next'].value_counts().to_dict())
pr('  tsd 漲跌價差一致', int(Q['tsd_consistent'].sum()), '／', len(Q), '；期間事件', int(Q['n_events'].sum()))
pr('  v2 ret 與 收/前收−1 差 >1e-12：', int(((Q['ret_v2'] - Q['ret_mine']).abs() > 1e-12).sum()), '；v2 flag', Q['flag_v2'].value_counts().to_dict(), '；v1 flag', Q['flag_v1_next'].value_counts().to_dict())
pr('  v1 ret 與 v2 ret 實質不同（>1e-12）', Q[(Q['ret_v1_next'] - Q['ret_v2']).abs() > 1e-12][['code', 'ret_v1_next', 'ret_v2']].values.tolist())
pr('  假列收盤＝前收的檔數', int((Q['close_fake13'] == Q['close_prev']).sum()), '；假列 v1 ret≠0 的檔數', int((Q['ret_v1_fake13'].abs() > 1e-12).sum()))
pr('  兩日 v1 連乘／v2 單日 ≠1（>1e-9）的檔數', int(((Q['v1_over_v2_two_day'] - 1).abs() > 1e-9).sum()), '範圍', float(Q['v1_over_v2_two_day'].min()), float(Q['v1_over_v2_two_day'].max()))
pr('  假列收盤與前後收盤關係（前 8 檔）：', Q[['code', 'close_prev', 'close_fake13', 'close_next', 'ret_v1_fake13']].head(8).values.tolist())
