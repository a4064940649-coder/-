# MON-27 m3：事件層獨立重算（不論名額、位移 0、主口徑可買鏈）、2011～2014 不可買原因、≥10 筆無前視抽查、處置期間限制抽查。
import sys, math, numpy as np, pandas as pd
AG = '/home/user/-/research/tw_stock_selection/agents/'
sys.path.insert(0, AG + 'long_tool'); import longtool as T
P, U = T.panel(); T._set_version('v3'); IDX = P.IDX; iv = IDX.values; NT = len(IDX)
d = pd.read_csv(AG + 'o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv', dtype={'code': str})
for c in ('announce', 'start', 'end'): d[c] = pd.to_datetime(d[c])
dall = d.copy()
d = d[d.code.isin(set(P.COLS))].copy()
d['sr'] = np.searchsorted(iv, d.start.values, 'left'); d['er'] = np.searchsorted(iv, d.end.values, 'right') - 1
d = d[(d.sr >= 1) & (d.sr < NT) & (d.er >= d.sr)].sort_values(['code', 'start', 'ordr'])
out = []
for code, g in d.groupby('code'):
    recs = g.to_dict('records'); i = 0
    while i < len(recs):
        r = recs[i]
        if r['kind'] != 'regular' or r['nth'] != 1: i += 1; continue
        e = r['er']; j = i + 1; ext = []
        while j < len(recs) and recs[j]['announce'] <= IDX[e]:
            ext.append(dict(ann=recs[j]['announce'], planned_last=IDX[e], new_end=recs[j]['end'], kind=recs[j]['kind'], nth=recs[j]['nth']))
            e = max(e, recs[j]['er']); j += 1
        out.append(dict(code=code, j=P.ci[code], sr=r['sr'], er=e, e0=r['er'], ext=ext, ann=r['announce'], start=r['start'], end0=r['end']))
        i = j
ch = pd.DataFrame(out)
R11 = int(np.searchsorted(iv, np.datetime64('2011-01-01'), 'left'))
m = ch[ch.sr >= R11].reset_index(drop=True)
m['elig'] = [bool(U[r.sr - 1, r.j]) for r in m.itertuples()]
# 2011～2014 不可買原因
print('== 2011～2014 原因（DISP 名單 regular nth1、公告年 2011～2014）')
raw = dall[(dall.kind == 'regular') & (dall.nth == 1) & (dall.start >= '2011-01-01') & (dall.start <= '2014-12-31')]
print(' DISP regular nth1 記錄', len(raw), '其中 91xx', int(raw.code.str.startswith('91').sum()), '不在面板（91xx 以外）', int((~raw.code.isin(set(P.COLS)) & ~raw.code.str.startswith('91')).sum()))
mm = m[(IDX[m.sr.values].year <= 2014)]
print(' 面板內鏈', len(mm), '可買', int(mm.elig.sum()))
for y in range(2011, 2015):
    rr = raw[raw.start.dt.year == y]; ms = mm[IDX[mm.sr.values].year == y]
    reasons = []
    for r in ms[~ms.elig].itertuples():
        k = r.sr - 1; c = P.C[k, r.j]
        amt60 = np.nanmean(P.AMT[max(0, k - 59):k + 1, r.j])
        reasons.append('91xx' if r.code.startswith('91') else '價<10' if (np.isfinite(c) and c < 10) else ('均額<1000萬' if amt60 < 1e7 else '其他'))
    print(f'  {y}: DISP nth1 {len(rr)}（91xx {int(rr.code.str.startswith("91").sum())}）, 面板鏈 {len(ms)}, 可買 {int(ms.elig.sum())}, 不可買原因 {pd.Series(reasons).value_counts().to_dict()}')
# 事件層
TK = T.cslib.tick; TAX = T.s10lib.TAX; FEE = float(sys.argv[1]) if len(sys.argv) > 1 else T.s10lib.FEE; print("FEE 用", FEE, "（引擎 s10lib.FEE＝", T.s10lib.FEE, "）")
rows = []
for r in m[m.elig].itertuples():
    s0, j = r.sr, r.j
    o = P.O[s0, j]
    if not (np.isfinite(o) and o > 0) or o >= P.LIMUP[s0, j] - 1e-9:
        rows.append(dict(st='limup', y=IDX[s0].year)); continue
    for lab, e in (('D', r.er), ('Dn', r.e0)):
        xr = e + 1
        if xr >= NT or not (np.isfinite(P.O[xr, j]) and P.O[xr, j] > 0):
            rows.append(dict(st='noexit', y=IDX[s0].year, lab=lab)); continue
        # 持有期：進場日開盤→出場日開盤；用還原收盤 G 串夜間，進出場用當日開盤／前日收盤
        gross = (P.CF[s0, j] / o) * (P.G[xr - 1, j] / P.G[s0, j]) * (P.O[xr, j] / P.REF[xr, j])
        cb = 0.5 * float(TK(o)) / o + 0.003 + FEE; ox = P.O[xr, j]; cs_ = 0.5 * float(TK(ox)) / ox + 0.003 + FEE + TAX
        net = gross * (1 - cs_) / (1 + cb) - 1
        b = P.E50O[xr] / P.E50O[s0] - 1
        rows.append(dict(st='ok', lab=lab, y=IDX[s0].year, mon=str(IDX[s0])[:7], ext=len(r.ext) > 0, ex=net - b, code=r.code))
E = pd.DataFrame(rows); E['ext'] = E['ext'].fillna(False).astype(bool)
print('status', E.drop_duplicates(subset=None).groupby(['st']).size().to_dict())
def summ(x):
    mo = x.groupby('mon').ex.mean(); t = mo.mean() / (mo.std(ddof=1) / math.sqrt(len(mo)))
    return f'n {len(x)} 平均 {x.ex.mean()*100:+.2f}% 中位數 {x.ex.median()*100:+.2f}% t {t:.2f}（{len(mo)} 月）'
for lab in ('D', 'Dn'):
    o = E[(E.st == 'ok') & (E.lab == lab)]
    print(f'== 事件層 {lab}: 全部', summ(o))
    print('   延長', summ(o[o.ext]), '| 非延長', summ(o[~o.ext]))
    for nm, a, b in (('2011-2014', 2011, 2014), ('2015-2018', 2015, 2018), ('2019-2023', 2019, 2023), ('2024-', 2024, 2100)):
        q = o[(o.y >= a) & (o.y <= b)]
        print(f'   {nm}', summ(q), '| 非延長', summ(q[~q.ext]))
# 無前視抽查（≥10 筆；固定種子抽 8 條延長鏈＋6 條一般鏈）
rng = np.random.default_rng(27)
ex_ = m[m.ext.map(len) > 0]; ne_ = m[m.ext.map(len) == 0]
pick = pd.concat([ex_.iloc[rng.choice(len(ex_), 8, replace=False)], ne_.iloc[rng.choice(len(ne_), 6, replace=False)]])
print('== 無前視抽查 14 筆（訊號列＝起日前一交易日；買＝起日開盤；賣＝最後一天的次一交易日開盤）')
for r in pick.itertuples():
    k = r.sr - 1
    s = f'{r.code} 公告 {r.ann.date()} 訊號列 {IDX[k].date()} 起日 {r.start.date()} 進場 {IDX[r.sr].date()} 原最後一天 {r.end0.date()}'
    s += f' | 公告<進場 {r.ann < IDX[r.sr]} 公告≤訊號列 {r.ann <= IDX[k]}'
    for x in r.ext:
        s += f' | 延長: 公告 {x["ann"].date()} ≤ 原定最後一天 {x["planned_last"].date()}：{x["ann"] <= x["planned_last"]}，延到 {x["new_end"].date()}（{x["kind"]}/nth{x["nth"]}）'
    s += f' | 最終最後一天 {IDX[r.er].date()} 賣出日 {IDX[min(r.er+1, NT-1)].date()} 可買 {r.elig}'
    print(' ', s)
# 公告日晚於訊號列（非交易日公告）的筆數
print('公告日 > 訊號列日期（週末等非交易日公告）的主口徑鏈數', int(sum(r.ann > IDX[r.sr - 1] for r in m.itertuples())), '／', len(m))
print('公告日 == 訊號列日期', int(sum(r.ann == IDX[r.sr - 1] for r in m.itertuples())), '；公告日 < 訊號列日期', int(sum(r.ann < IDX[r.sr - 1] for r in m.itertuples())))
