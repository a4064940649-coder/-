#!/usr/bin/env python3
"""MON-47 第 3 步：自寫重算 walk-forward、三環境、GAPUP 狀態分日（研究員未存檔，本程式存 gap_state_split.csv）、D4、容量（1 億）、
事後容量版本（拿掉上限、100 萬）、交易統計、逐年、七段空頭、相關、紙上追蹤訊號、單一帳戶實作檢查（切換賣光／買回、成交值上限、成本、無前視）。
python3 -I -B mon47_extra.py"""
import sys, time, json, pickle
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mon47_lib as M  # noqa: E402

OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon47')
t_ = time.time()
D = M.load(); F = M.frozen_scores(D); IDX = D['IDX']
K = pickle.load(open(SCR / 'navs.pkl', 'rb'))
navs, res, sig = K['navs'], K['res'], K['sig']
assert sig == M.gap_signals(IDX, D['MONEY'])
e50 = navs['E50']; t0 = int(np.where(IDX == M.T0)[0][0])
R = json.load(open(M.AG / 'mix03/results.json'))
P = json.load(open(M.AG / 'mix03/posthoc.json'))
out = {}


def pr(*a):
    print(*a, flush=True)


def wdx(a, b):
    return (IDX >= pd.Period(a, 'M').start_time) & (IDX <= pd.Period(b, 'M').end_time)


# ===================== 1) walk-forward
pr('== walk-forward')
prev = None; rs = []; wy = []
for Y in range(2012, 2027):
    a = {n: M.st(navs[n], '2008-01', f'{Y-1}-12')['sharpe'] for n in M.HYB}
    t3 = sorted(M.HYB, key=lambda n: (-a[n], n))[:3]
    b = {n: M.st(navs[n], f'{Y-2}-01', f'{Y-1}-12')['sharpe'] for n in t3}
    pk = sorted(t3, key=lambda n: (-b[n], n))[0]
    nv = navs[pk]; r = nv.pct_change().loc[str(Y)].to_numpy().copy()
    if pk != prev:
        r[0] = (1 + r[0]) * (1 - 0.012) - 1
    rs.append(pd.Series(r, index=nv.loc[str(Y)].index))
    re = e50.pct_change().loc[str(Y)].to_numpy()
    wy.append(dict(year=Y, pick=pk, switched=pk != prev, ret=float(np.prod(1 + r) - 1), e50=float(np.prod(1 + re) - 1)))
    prev = pk
wr = pd.concat(rs)
wnav = pd.concat([pd.Series([1.0], index=[IDX[IDX < wr.index[0]][-1]]), pd.Series(np.cumprod(1 + wr.to_numpy()), index=wr.index)])
wf = pd.DataFrame(wy); wf.to_csv(OUT / 'wf_mine.csv', index=False)
rw = R['wf']['years']
pr(wf.to_string())
pr('與 results.json 逐年選格相同', all(x['pick'] == y['pick'] for x, y in zip(wy, rw)), '年報酬最大差', max(abs(x['ret'] - y['ret']) for x, y in zip(wy, rw)))
for nm, s in (('WF', wnav), ('0050', e50), ('H_CASH', navs['H_CASH']), ('C_SEL', navs['C_SEL']), ('C_GAP', navs['C_GAP'])):
    x = M.st(s, '2012-01', '2026-10'); pr(f'  {nm} 2012-01～2026-10 {x["cagr"]:.4f}／{x["mdd"]:.4f}／{x["sharpe"]:.3f}')
pr('  換格次數（不含第一年）', int(wf['switched'].sum()) - 1)

# ===================== 2) 三環境
pr('== 三環境（第 t 日用 t−1 收盤環境；MIX-02 定義）')
reg = pd.Series(np.r_[1, F['reg_daily'][:-1]], index=IDX)
rows = []
for n in ['H_CASH', 'H_MIX', 'C_SEL', 'C_GAP', 'C_5050', 'E50']:
    for w in ('train', 'oos', 'full'):
        x = M.win(navs[n], *M.WINS[w]); r = x.pct_change().dropna(); rb = e50.reindex(x.index).pct_change().dropna()
        lab = reg.reindex(r.index).to_numpy()
        for c, cn in enumerate(('bull', 'range', 'bear')):
            m = lab == c; a = r.to_numpy()[m]; b = rb.to_numpy()[m]
            g = np.r_[1, np.cumprod(1 + a)]
            rows.append(dict(cell=n, win=w, regime=cn, days=int(m.sum()), cagr=M.ann_of(a), mdd=float((g / np.maximum.accumulate(g) - 1).min()),
                             sharpe=M.sh(a), beat_e50_day=float((a > b).mean())))
RG = pd.DataFrame(rows); RG.to_csv(OUT / 'regime_mine.csv', index=False)
pr(RG[RG.cell.isin(['H_CASH', 'E50']) | (RG.win == 'oos')].round(4).to_string())
mx = 0
for _, x in RG.iterrows():
    if x['cell'] in R['regime'] and x['win'] in R['regime'][x['cell']]:
        q = R['regime'][x['cell']][x['win']][x['regime']]
        mx = max(mx, abs(q['strat']['cagr'] - x['cagr']), abs(q['strat']['mdd'] - x['mdd']), abs(q['beat_e50_day'] - x['beat_e50_day']))
pr('三環境與 results.json 最大差', mx)

# ===================== 3) GAPUP 狀態分日（研究員第五節，未存檔）
pr('== GAPUP 狀態分日（第 t 日報酬歸屬 t−1 收盤後的 GAPUP 狀態）')
stt = res['H_CASH']['state']
rows = []
for defn, s_used in (('state(t-1)', stt.shift(1)), ('state(t)', stt)):
    for w in ('train', 'oos', 'full'):
        x = M.win(navs['C_SEL'], *M.WINS[w]); ix = x.index[1:]
        for nm in ('C_SEL', 'E50', 'H_CASH', 'H_MIX', 'C_GAP'):
            r = navs[nm].pct_change().reindex(ix)
            for v in (1, 0):
                m = (s_used.reindex(ix) == v).to_numpy()
                rows.append(dict(defn=defn, win=w, series=nm, gap_state=v, days=int(m.sum()), ann=M.ann_of(r.to_numpy()[m]), cum=float(np.prod(1 + r.to_numpy()[m]) - 1)))
GS = pd.DataFrame(rows); GS.to_csv(OUT / 'gap_state_split.csv', index=False)
pr(GS[GS.series.isin(['C_SEL', 'E50'])].pivot_table(index=['defn', 'win', 'gap_state'], columns='series', values=['ann', 'days']).round(4).to_string())

# ===================== 4) D4
pr('== D4')
d4 = {}
for n in ('H_CASH', 'C_SEL'):
    tr = res[n]['trades'].copy(); tr['pnl'] = tr['proceeds'] - tr['cost']; tr['ret'] = tr['proceeds'] / tr['cost'] - 1
    ov = tr[IDX[tr['t_out'].to_numpy()] >= pd.Timestamp('2019-04-01')].sort_values('pnl', ascending=False)
    pos_ = ov[ov.pnl > 0]
    ovr = ov.sort_values('ret', ascending=False)
    d4[n] = dict(n_eps=len(ov), top10_share_pnl=float(ov.head(10).pnl.sum() / ov.pnl.sum()), top10_share_ret=float(ovr.head(10).ret.sum() / ov.ret.sum()),
                 n_open_in_top10=int((~ov.head(10).closed).sum()))
    for k in (5, 10):
        ban = {}
        for _, x in ov.head(k).iterrows():
            ban.setdefault(int(x['j']), []).append((int(x['t_in']), int(x['t_out'])))
        s = M.st(M.combo(D, F, M.CELLS[n], sig, ban=ban)['nav'], *M.OOS)
        d4[n][f'ban{k}'] = s; d4[n][f'codes{k}'] = [str(D['COLS'][int(j)]) for j in ov.head(k)['j']]
        q = R['d4'][n][f'ban_top{k}']
        pr(f"  {n} 禁前 {k}（{d4[n][f'codes{k}']}）：{s['cagr']:.4f}／{s['sharpe']:.3f}（results {q['oos']['cagr']:.4f}／{q['oos']['sharpe']:.3f}，代號同 {q['codes']==d4[n][f'codes{k}']}）")
    pr(f"  {n} 樣本外出場段 {d4[n]['n_eps']}；前 10 占損益（元口徑，含未平倉）{d4[n]['top10_share_pnl']:.3f}；規模中性（報酬率）{d4[n]['top10_share_ret']:.3f}；前 10 中未平倉 {d4[n]['n_open_in_top10']}")
out['d4'] = d4

# ===================== 5) 容量 1 億（PREREG 描述）與 posthoc 版本
pr('== 容量')
oosix = M.win(navs['H_CASH'], *M.OOS).index[1:]
for n in ('H_CASH', 'C_SEL'):
    r = M.combo(D, F, M.CELLS[n], sig, capital=1e8); s = M.st(r['nav'], *M.OOS)
    q = R['capacity'][n]
    pr(f"  1 億 {n}: {s['cagr']:.4f}／{s['mdd']:.4f}／{s['sharpe']:.3f}；股票比例 {r['fs'].loc[oosix].mean():.3f}（results {q['oos']['cagr']:.4f}／{q['oos']['sharpe']:.3f}／{q['avg_stock_frac_oos']:.3f}）")
VAR = {'正式（1,000 萬、5% 上限）': (1e7, 0.05), '拿掉成交值上限（1,000 萬）': (1e7, 1e12), '100 萬（5% 上限）': (1e6, 0.05)}
mxp = 0; pv = {}
for vn, (cap, pct) in VAR.items():
    for n in ('H_CASH', 'C_SEL', 'H_MIX', 'C_5050'):
        r = M.combo(D, F, M.CELLS[n], sig, capital=cap, cap_pct=pct); s = M.st(r['nav'], *M.OOS)
        st_ = r['state'].loc[oosix]; on = (st_.shift(1) == 1) & (st_ == 1)
        fs = float(r['fs'].loc[oosix].mean()); fon = float(r['fs'].loc[oosix][on].mean())
        q = P['variants'][vn][n]
        mxp = max(mxp, abs(q['oos']['cagr'] - s['cagr']), abs(q['oos']['mdd'] - s['mdd']), abs(q['oos']['sharpe'] - s['sharpe']), abs(q['avg_stock_frac'] - fs), abs(q['avg_stock_frac_when_on'] - fon))
        pv[(vn, n)] = s
        pr(f"  {vn} {n}: {s['cagr']:.4f}／{s['mdd']:.4f}／{s['sharpe']:.3f}；股票 {fs:.3f}（在場 {fon:.3f}）")
pr('  posthoc.json 對照最大差', mxp)
f_, u_ = pv[('正式（1,000 萬、5% 上限）', 'H_CASH')], pv[('拿掉成交值上限（1,000 萬）', 'H_CASH')]
su = pv[('拿掉成交值上限（1,000 萬）', 'C_SEL')]; sb = M.st(e50, *M.OOS)
pr(f"  回撤拆解：H_CASH 比 0050 淺 {(f_['mdd']-sb['mdd'])*100:.2f} 點；GAPUP（無上限 C_SEL→H_CASH）{(u_['mdd']-su['mdd'])*100:.2f}；容量閒置 {(f_['mdd']-u_['mdd'])*100:.2f}；"
   f"無上限 H_CASH 比 0050 淺 {(u_['mdd']-sb['mdd'])*100:.2f}；容量壓低年化 {(u_['cagr']-f_['cagr'])*100:.2f} 點")

# ===================== 6) 交易統計（H_CASH）
pr('== 交易統計 H_CASH')
def trade_stats(r, nav, a, b):
    tr = r['trades']; tin = IDX[tr['t_in'].to_numpy()]
    x = tr[(tin >= pd.Period(a, 'M').start_time) & (tin <= pd.Period(b, 'M').end_time)]
    pnl = x['proceeds'] - x['cost']
    w = M.win(nav, a, b); yrs = (len(w) - 1) / M.ANN; avg = w.mean()
    cw = r['cost'].loc[w.index[1:]].sum(); bw = r['buy'].loc[w.index[1:]].sum(); gain = w.iloc[-1] - w.iloc[0]
    mn = nav.resample('ME').last().pct_change(); me = e50.resample('ME').last().pct_change()
    mm = pd.concat([mn, me], axis=1).dropna().loc[pd.Period(a, 'M').start_time:pd.Period(b, 'M').end_time]
    s = r['state'].loc[w.index[1:]]
    pos_ = pnl[pnl > 0].sort_values(ascending=False)
    return dict(n=len(x), win=float((pnl > 0).mean()), hold=float((x.t_out - x.t_in).mean()), turnover=float(bw / avg / yrs), cost_pp=float(cw / avg / yrs * 100),
                cost_share=float(cw / (gain + cw)), top10=float(pos_.head(10).sum() / pnl.sum()), stock=float(r['fs'].loc[w.index[1:]].mean()),
                mpos=float((mm.iloc[:, 0] > 0).mean()), mbeat=float((mm.iloc[:, 0] > mm.iloc[:, 1]).mean()), on=float((s == 1).mean()), sw=int((s.diff().abs() > 0).sum()))
for w in ('train', 'oos'):
    x = trade_stats(res['H_CASH'], navs['H_CASH'], *M.WINS[w]); q = R['trade_stats']['H_CASH'][w]
    pr(f'  {w}', {k: round(v, 4) for k, v in x.items()})
    pr(f'   results', {k: (round(v, 4) if isinstance(v, float) else v) for k, v in q.items()})
x2 = trade_stats(res['H_CASH__x2'], navs['H_CASH__x2'], *M.OOS); pr('  ×2 樣本外成本 pp', round(x2['cost_pp'], 3))
st_ = res['H_CASH']['state']; ixo = M.win(navs['H_CASH'], *M.OOS).index[1:]
onm = (st_.shift(1).loc[ixo] == 1)
pr(f"  樣本外平均股票曝險 {res['H_CASH']['fs'].loc[ixo].mean():.3f}；GAPUP(t−1) 在場日 {res['H_CASH']['fs'].loc[ixo][onm].mean():.3f}、離場日 {res['H_CASH']['fs'].loc[ixo][~onm].mean():.4f}；"
   f"C_SEL 在場日 {res['C_SEL']['fs'].loc[ixo][onm].mean():.3f}")

# ===================== 7) 逐年、空頭、相關
pr('== 逐年')
def yearly(nv):
    y = nv.groupby(nv.index.year).last(); p = nv.iloc[0]; o = {}
    for k, v in y.items():
        o[k] = v / p - 1; p = v
    return o
yh, ye = yearly(navs['H_CASH']), yearly(e50)
pr('  H_CASH／0050', {k: (round(yh[k]*100, 1), round(ye[k]*100, 1)) for k in range(2019, 2027)})
pr('  樣本外年度贏 0050', [k for k in range(2019, 2027) if yh[k] > ye[k]])
pr('== 七段空頭（段內報酬／段內回撤）')
for n in ('H_CASH', 'E50', 'C_SEL'):
    o = []
    for k, (a, b) in M.BEARS.items():
        s = navs[n]; pre = s.loc[:pd.Timestamp(a) - pd.Timedelta(days=1)]; x = pd.concat([pre.iloc[-1:], s.loc[a:b]])
        o.append((k, round((x.iloc[-1] / x.iloc[0] - 1) * 100, 1), round((x / x.cummax() - 1).min() * 100, 1)))
    pr(' ', n, o)
rr = pd.DataFrame({n: navs[n].pct_change() for n in ('C_SEL', 'C_GAP', 'E50', 'H_CASH')}).loc[pd.Timestamp('2019-04-01'):].dropna()
pr('== 樣本外日報酬相關\n', rr.corr().round(2).to_string())

# ===================== 8) 紙上追蹤訊號
ex = sorted(sig)
pr('== 最近 6 個執行日', [(str(IDX[x].date()), str(pd.Period(IDX[x], 'M') - 2), sig[x]) for x in ex[-6:]],
   '；2026-11／12', {m: M.gap_state(D['MONEY'], pd.Period(m, 'M')) for m in ('2026-11', '2026-12')}, '；貨幣最後月', str(D['MONEY'].dropna().index.max()))

# ===================== 9) 實作檢查
pr('== 單一帳戶實作檢查（H_CASH、H_MIX、H_E50）')
xs = [x for x in ex if x > t0]
sw_off = [x for x in xs if sig[x] == 0 and sig[ex[ex.index(x) - 1]] == 1]
sw_on = [x for x in xs if sig[x] == 1 and sig[ex[ex.index(x) - 1]] == 0]
fs = res['H_CASH']['fs']
pr(f'  切換：離場 {len(sw_off)} 次、進場 {len(sw_on)} 次（全期；含 t0 決策 {sig[t0]}）')
left = [(str(IDX[x+1].date()), round(fs.loc[IDX[x+1]], 4)) for x in sw_off if fs.loc[IDX[x+1]] > 1e-9]
pr('  離場 x+1 收盤仍有股票（賣不掉）', left or '無')
offdays = res['H_CASH']['state'].shift(1) == 0
pr(f'  GAPUP(t−1)=0 的日子 H_CASH 股票比例最大 {fs[offdays].max():.4f}（>0 的天數 {int((fs[offdays] > 1e-9).sum())}）；0050 比例最大 {res["H_CASH"]["fe"].max():.4f}')
tr = res['H_CASH']['trades']
ent_ok = set(x + 1 for x in sw_on) | set(s + 1 for k, s in enumerate(F['S']) if IDX[s].month in (3, 6, 9, 12)) | {t0 + 1}
pr(f'  H_CASH 交易進場日都在（進場 x+1 或季換股日）：{tr.t_in.isin(ent_ok).all()}；出場日分布：離場 x+1 {int(tr.t_out.isin([x+1 for x in sw_off]).sum())}、季換股日 '
   f'{int(tr.t_out.isin([s+1 for s in F["S"]]).sum())}、其他（賣不掉延後／下市／期末）{int((~tr.t_out.isin([x+1 for x in sw_off] + [s+1 for s in F["S"]])).sum())}')
# 成交值上限：每段第一筆買進（t_in）金額 ≤ 5%×adv20（季換股用季訊號 adv，再進場用最近月底訊號 adv）
S = F['S']; bad = 0; ratios = []
for _, x in tr.iterrows():
    t = int(x.t_in)
    k = int(np.searchsorted(S, t, side='left')) - 1
    a = F['adv20'][k, int(x.j)]
    ratios.append(x.cost / a)
ratios = np.array(ratios)
pr(f'  進場成本÷(進場前最近月底 20 日均成交值)：最大 {ratios.max():.4f}（上限 5%×(1+滑價+手續費)≈0.0520）；>0.0525 的筆數 {int((ratios > 0.0525).sum())}（同一段可能多次加碼，僅參考）')
# 成本實扣
for n in ('H_CASH', 'H_MIX', 'H_E50'):
    r = res[n]; cs = r['cost']; days_sw = [IDX[x + 1] for x in sw_off + sw_on] + [IDX[x] for x in sw_off + sw_on]
    pr(f'  {n} 總成本 {cs.sum():,.0f} 元；切換日(x、x+1)成本 {cs.reindex(days_sw).sum():,.0f}；0050 交易 {len(r["elog"])} 筆、成本 {r["elog"]["cost"].sum():,.0f}')
# 無前視：截斷貨幣資料（只留資料月 ≤ 執行月−2）逐執行日重算訊號
same = all(M.gap_state(D['MONEY'][D['MONEY'].index <= pd.Period(IDX[x], 'M') - 2], pd.Period(IDX[x], 'M')) == sig[x] for x in ex)
pr('  截斷貨幣資料到「執行月−2」逐日重算訊號，全部相同：', same)
# 未來貨幣資料改動不影響過去淨值：把 2020-06 以後資料月加 +5pp 雜訊
mn = D['MONEY'].copy(); m = mn.index >= pd.Period('2020-06', 'M'); mn.loc[m, 'm1b_yoy'] += np.random.default_rng(1).normal(0, 5, m.sum())
sg2 = M.gap_signals(IDX, mn); first = min(x for x in ex if sg2[x] != sig[x])
r2 = M.combo(D, F, M.CELLS['H_CASH'], sg2)['nav']
pr(f'  竄改 2020-06 起資料月後，第一個改變的執行日 {IDX[first].date()}（資料月 {pd.Period(IDX[first], "M") - 2}）；之前（含當日）淨值最大差 '
   f'{float((r2 - navs["H_CASH"]).loc[:IDX[first]].abs().max()):.6f} 元；當日之後第一天差 {float((r2 - navs["H_CASH"]).loc[IDX[first+1]]):.2f}')
pr(f'完成 {time.time()-t_:.0f} 秒')
