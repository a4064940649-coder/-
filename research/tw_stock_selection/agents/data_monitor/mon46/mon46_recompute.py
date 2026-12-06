#!/usr/bin/env python3
"""MON-46：自寫程式全重算 MIX-02（不 import 研究員程式；只用 mon46_lib）。
142 格嚴成本、RS 擬合、選格、全表、PBO（CSCV）、成本×2、K1～K5、walk-forward、D4、三環境、交易統計、財報替代、逐年、SURGE 相關、DSR（N 4,722／4,733）；
並與 agents/mix02/nav_main.csv.gz、results.json 逐一比對。python3 -I -B mon46_recompute.py → recompute_stdout.txt、recompute_*.csv"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon46_lib as L  # noqa: E402

MX = L.AG / 'mix02'
TR, TU, OOS, FULL = ('2008-01', '2016-12'), ('2017-01', '2019-03'), ('2019-04', '2026-10'), ('2008-01', '2026-10')
WINS = dict(train=TR, tune=TU, oos=OOS, full=FULL)
t_start = time.time()


def P(*a):
    print(*a, flush=True)


D = L.load_all(); F = L.factors(D); IDX = D['IDX']
P('資料：', D['info'], '；訊號日', len(F['S']), IDX[F['S'][0]].date(), '～', IDX[F['S'][-1]].date(), '；股池中位數', int(np.median(F['U'].sum(1))))
fa = lambda k: str(IDX[F['S'][np.argmax(np.isfinite(F['Rk'][k]).any(1))]].date())
P('首個可得訊號日：價值', fa('V'), '營收', fa('GR'), '財報', fa('GF'))
SP = L.cells()
t0 = int(np.where(IDX == L.T0)[0][0])
E50 = pd.Series(D['E50'][t0:] / D['E50'][t0] * L.CAP0, IDX[t0:])
navs, res = {}, {}
for n, sp in SP.items():
    if sp['kind'] != 'rs':
        r = L.run(D, F, L.score_of(F, sp), sp['N'], sp['reb'], L.EXPO[sp['E']]); navs[n] = r['nav']; res[n] = r
G2 = [n for n in SP if SP[n]['fam'] == 'G2']


def fit_rs(endm):
    S = F['S']; dates = IDX[S]; endp = pd.Period(endm, 'M').end_time
    best, bv = None, -np.inf; per = {}
    for n in G2:
        v = navs[n].reindex(dates).to_numpy(); per[n] = v[1:] / v[:-1] - 1
        s = L.sh(navs[n].loc[:endp].pct_change().dropna().to_numpy())
        if s > bv:
            best, bv = n, s
    ok = dates[1:] <= endp; out, det = {}, {}
    for c in range(3):
        bn, bs = None, -np.inf
        for n in G2:
            m = ok & (F['reg'][:-1] == c) & np.isfinite(per[n])
            if m.sum() < 6:
                continue
            x = per[n][m]; sd = x.std(ddof=1); v = x.mean() / sd if sd > 0 else -np.inf
            if v > bs:
                bn, bs = n, v
        out[c] = (bn or best)[2:]; det[c] = (out[c], bs if bn else None)
    return out, det


rsmap, rsdet = fit_rs(TR[1])
P('環境切換（訓練段）：', rsdet)
for E in ('E1', 'E2', 'E3', 'E4'):
    sp = SP[f'RS_{E}']; r = L.run(D, F, L.score_of(F, sp, rsmap), 20, 'M', L.EXPO[E]); navs[f'RS_{E}'] = r['nav']; res[f'RS_{E}'] = r
ELIG = [n for n in SP if SP[n]['fam'] != 'G1']


def select(nv, cand, tr, tu):
    a = {n: L.st(nv[n], *tr)['sharpe'] for n in cand}
    t5 = sorted(cand, key=lambda n: (-np.nan_to_num(a[n], nan=-9), n))[:5]
    b = {n: L.st(nv[n], *tu)['sharpe'] for n in t5}
    return sorted(t5, key=lambda n: (-np.nan_to_num(b[n], nan=-9), n))[0], t5, a, b


pick, top5, shtr, shtu = select(navs, ELIG, TR, TU)
P('訓練前 5：', [(n, round(shtr[n], 4)) for n in top5], '；調校：', {n: round(v, 4) for n, v in shtu.items()}, '→ 凍結', pick)
# ---- 與正式 nav_main 逐日比對
NM = pd.read_csv(MX / 'nav_main.csv.gz', parse_dates=['date'], index_col='date')
cmp = []
for n in list(navs) + ['E50']:
    mine = E50 if n == 'E50' else navs[n]
    x = NM[n]; rel = ((mine - x).abs() / x).max()
    cmp.append(dict(cell=n, max_rel_diff=float(rel), max_abs_diff=float((mine - x).abs().max())))
cmp = pd.DataFrame(cmp); cmp.to_csv(HERE / 'recompute_nav_compare.csv', index=False)
P(f'逐日淨值比對 {len(cmp)} 條（含 E50）：最大相對差 {cmp.max_rel_diff.max():.2e}（{cmp.loc[cmp.max_rel_diff.idxmax(), "cell"]}），最大絕對差 {cmp.max_abs_diff.max():.4f} 元（CSV 取 2 位小數）')
# ---- 全表
RJ = json.load(open(MX / 'results.json'))
rows, worst = [], 0.0
for n in list(SP) + ['E50']:
    nv = E50 if n == 'E50' else navs[n]
    for w, ab in WINS.items():
        s = L.st(nv, *ab); o = RJ['table'][n][w]
        d = max(abs(s['cagr'] - o['cagr']), abs(s['mdd'] - o['mdd']), abs(s['sharpe'] - o['sharpe']))
        worst = max(worst, d)
        rows.append(dict(cell=n, fam=SP[n]['fam'] if n in SP else '', win=w, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], max_diff_vs_results=d))
tab = pd.DataFrame(rows); tab.to_csv(HERE / 'recompute_table.csv', index=False)
P(f'全表 143 列×4 段 年化／MDD／Sharpe 與 results.json 最大差 {worst:.2e}')
# ---- PBO
mr = pd.DataFrame({n: navs[n].resample('ME').last().pct_change() for n in ELIG})
m1 = mr.loc['2008-01-01':'2019-03-31'].dropna(how='any'); m2 = mr.loc['2008-01-01':].dropna(how='any')
pb, pbf = L.pbo(m1.to_numpy()), L.pbo(m2.to_numpy())
P(f'PBO 2008-01～2019-03：{pb}；全期（描述）：{pbf}')
# ---- 成本×2、判定
sp = SP[pick]; rsm = rsmap if sp['kind'] == 'rs' else None
r2 = L.run(D, F, L.score_of(F, sp, rsm), sp['N'], sp['reb'], L.EXPO[sp['E']], ck=2.0)
x2rel = float(((r2['nav'] - NM[f'{pick}__x2']).abs() / NM[f'{pick}__x2']).max())
s1 = L.st(navs[pick], *OOS, nt=4722); s1b = L.st(navs[pick], *OOS, nt=4733); s2 = L.st(r2['nav'], *OOS); sb = L.st(E50, *OOS)
P(f'成本×2 逐日最大相對差 {x2rel:.2e}')
P(f'凍結 樣本外 嚴 {s1}｜DSR N4733 {s1b["dsr"]:.5f}')
P(f'      ×2 {s2}｜0050 {sb}')
for nt in (4570, 4579, 4590, 4722, 4733, 1):
    P(f'   DSR N={nt}: {L.st(navs[pick], *OOS, nt=nt)["dsr"]:.5f}')
# ---- walk-forward
cache = {}; wr, rows, prev = [], [], None
for Y in range(2012, 2027):
    endm = f'{Y - 1}-12'; mp, _ = fit_rs(endm); kk = tuple(mp[c] for c in range(3))
    nv = {n: navs[n] for n in ELIG if not n.startswith('RS_')}
    for E in ('E1', 'E2', 'E3', 'E4'):
        if (kk, E) not in cache:
            cache[(kk, E)] = L.run(D, F, L.score_of(F, SP[f'RS_{E}'], mp), 20, 'M', L.EXPO[E])['nav']
        nv[f'RS_{E}'] = cache[(kk, E)]
    pk, _, _, _ = select(nv, list(nv), ('2008-01', endm), (f'{Y - 2}-01', endm))
    x = nv[pk]; yy = x.loc[str(Y)]; r = (yy / x.shift(1).loc[yy.index] - 1).to_numpy()
    if pk != prev:
        r = r.copy(); r[0] = (1 + r[0]) * (1 - 0.012) - 1
    e = E50.loc[str(Y)]; re = (e / E50.shift(1).loc[e.index] - 1).to_numpy()
    wr.append(pd.Series(r, yy.index)); rows.append(dict(year=Y, pick=pk, rs=kk, switched=pk != prev, ret=float(np.prod(1 + r) - 1), e50=float(np.prod(1 + re) - 1),
                                                        sh=L.sh(r), sh_e50=L.sh(re)))
    prev = pk
wf = pd.DataFrame(rows); wf.to_csv(HERE / 'recompute_wf.csv', index=False)
w = pd.concat(wr); wn = pd.Series(np.cumprod(1 + w.to_numpy()), w.index)
wn = pd.concat([pd.Series([1.0], [E50.index[E50.index < w.index[0]][-1]]), wn])
wst = L.st(wn, '2012-01', '2026-10'); west = L.st(E50, '2012-01', '2026-10')
ow = RJ['verdict']['wf']['years']
same_pick = all(a['pick'] == b for a, b in zip(ow, wf['pick'])) and all(abs(a['ret'] - b) < 1e-9 for a, b in zip(ow, wf['ret']))
P(wf.to_string(index=False))
P(f'WF 串接 2012～2026：{wst}；0050 {west}；年度 Sharpe 平均 {np.nanmean(wf.sh):.4f} 對 {np.nanmean(wf.sh_e50):.4f}；逐年選格與年報酬與 results 相同：{same_pick}；不同格數 {wf.pick.nunique()}；贏 0050 年份 {list(wf.year[wf.ret > wf.e50])}')
K1 = s1['sharpe'] > sb['sharpe']; K2 = s1['mdd'] >= sb['mdd'] + 0.10; K3 = s1['cagr'] >= sb['cagr'] - 0.05
K4 = (s2['sharpe'] > sb['sharpe']) and (s2['mdd'] >= sb['mdd'] + .10) and (s2['cagr'] >= sb['cagr'] - .05)
K5 = pb['pbo'] < .5 and wst['sharpe'] > west['sharpe']
P(f'K1 {K1} K2 {K2} K3 {K3} K4 {K4}（×2：Sh {s2["sharpe"] > sb["sharpe"]}、MDD {s2["mdd"] >= sb["mdd"] + .1}、年化 {s2["cagr"] >= sb["cagr"] - .05}） K5 {K5}')
# ---- D4
trs = res[pick]['trades'].copy(); trs['pnl'] = trs.proceeds - trs.cost
ov = trs[IDX[trs.t_out.to_numpy()] >= pd.Timestamp('2019-04-01')].sort_values('pnl', ascending=False)
for k in (5, 10):
    ban = {}
    for _, x in ov.head(k).iterrows():
        ban.setdefault(int(x.j), []).append((int(x.t_in), int(x.t_out)))
    rb = L.run(D, F, L.score_of(F, sp, rsm), sp['N'], sp['reb'], L.EXPO[sp['E']], ban=ban)
    P(f'D4 禁前 {k}（{[D["COLS"][j] for j in ov.head(k).j]}）：樣本外 {L.st(rb["nav"], *OOS)}')
# 規模中性集中度：樣本外進場部位，依報酬率（proceeds/cost−1）排序，前 10 筆報酬率加總 ÷ 全部報酬率加總
o2 = trs[IDX[trs.t_in.to_numpy()] >= pd.Timestamp('2019-04-01')].copy(); o2['rr'] = o2.proceeds / o2.cost - 1
o2 = o2[IDX[o2.t_in.to_numpy()] <= pd.Timestamp('2026-10-31')]
P(f'樣本外進場 {len(o2)} 筆：元口徑前 10 大正損益占總損益 {o2.pnl[o2.pnl > 0].nlargest(10).sum() / o2.pnl.sum():.4f}；'
  f'規模中性（報酬率）前 10 占報酬率加總 {o2.rr[o2.rr > 0].nlargest(10).sum() / o2.rr.sum():.4f}；未結（期末估值）{int((~o2.closed).sum())} 筆')
# ---- 交易統計（與 results.json trade_stats 比）
def treport(r, a, b):
    t = r['trades']; ti = IDX[t.t_in.to_numpy()]
    x = t[(ti >= pd.Period(a, 'M').start_time) & (ti <= pd.Period(b, 'M').end_time)]; pnl = x.proceeds - x.cost
    nav = L.win(r['nav'], a, b); yrs = (len(nav) - 1) / 245; av = nav.mean()
    cw = r['cost'].loc[nav.index[1:]].sum(); bw = r['buy'].loc[nav.index[1:]].sum(); gain = nav.iloc[-1] - nav.iloc[0]
    m1 = r['nav'].resample('ME').last().pct_change(); m0 = E50.resample('ME').last().pct_change()
    mm = pd.concat([m1, m0], axis=1).dropna().loc[pd.Period(a, 'M').start_time:pd.Period(b, 'M').end_time]
    return dict(n=len(x), win=float((pnl > 0).mean()), hold=float((x.t_out - x.t_in).mean()), turn=float(bw / av / yrs), cost_pp=float(cw / av / yrs * 100),
                cost_share=float(cw / (gain + cw)), top10=float(pnl[pnl > 0].nlargest(10).sum() / pnl.sum()), frac=float(r['frac'].loc[nav.index[1:]].mean()),
                mpos=float((mm.iloc[:, 0] > 0).mean()), mbeat=float((mm.iloc[:, 0] > mm.iloc[:, 1]).mean()))
refs = [n for n in SP if SP[n]['fam'] == 'G1']
tw = 0.0
for n in [pick] + refs:
    for w_, ab in (('train', TR), ('oos', OOS), ('full', FULL)):
        a = treport(res[n], *ab); o = RJ['trade_stats'][n][w_]
        mp_ = dict(n='n_trades', win='win_rate', hold='avg_hold_days', turn='turnover_per_year', cost_pp='cost_pct_nav_per_year', cost_share='cost_share_of_gross',
                   top10='top10_share_of_pnl', frac='avg_stock_frac', mpos='month_pos', mbeat='month_beat_e50')
        d = max(abs(a[k] - (o[v] if o[v] is not None else np.nan)) for k, v in mp_.items())
        tw = max(tw, d)
        if n == pick or w_ == 'oos':
            P(f'  交易統計 {n} {w_}: ' + ', '.join(f'{k} {v:.4f}' for k, v in a.items()))
a2 = treport(r2, *OOS); P(f'  ×2 樣本外：{a2}')
P(f'交易統計 7 格×3 段 10 項與 results.json 最大差 {tw:.2e}')
x2refs = {}
for n in refs:
    rr = L.run(D, F, L.score_of(F, SP[n]), 20, 'M', (1, 1, 1), ck=2.0)
    x2refs[n] = L.st(rr['nav'], *FULL)['cagr']
P('單因子 ×2 全期年化：', {n: round(v * 100, 2) for n, v in x2refs.items()}, '；凍結 ×2 全期', round(L.st(r2['nav'], *FULL)['cagr'] * 100, 2))
# ---- 三環境
lab = pd.Series(np.r_[1, F['reg_daily'][:-1]], IDX)
def rtab(nav, a, b):
    x = L.win(nav, a, b); r = x.pct_change().dropna(); rb = E50.reindex(x.index).pct_change().dropna().reindex(r.index); lb = lab.reindex(r.index).to_numpy()
    out = {}
    for c, nm in enumerate(('bull', 'range', 'bear')):
        m = lb == c; aa, bb = r.to_numpy()[m], rb.to_numpy()[m]
        def s(z):
            g = np.cumprod(1 + z); gg = np.r_[1, g]
            return (g[-1] ** (245 / len(z)) - 1, (gg / np.maximum.accumulate(gg) - 1).min(), L.sh(z))
        out[nm] = dict(days=int(m.sum()), s=s(aa), e=s(bb), beat=float((aa > bb).mean()))
    return out
rw = 0.0
for w_, ab in (('train', TR), ('oos', OOS), ('full', FULL)):
    t_ = rtab(navs[pick], *ab); o = RJ['regime'][pick][w_]
    for nm in ('bull', 'range', 'bear'):
        rw = max(rw, abs(t_[nm]['s'][0] - o[nm]['strat']['cagr']), abs(t_[nm]['s'][1] - o[nm]['strat']['mdd']), abs(t_[nm]['e'][0] - o[nm]['e50']['cagr']),
                 abs(t_[nm]['beat'] - o[nm]['beat_e50_day']))
        P(f'  環境 {w_} {nm} {t_[nm]["days"]} 日：策略 年化 {t_[nm]["s"][0]*100:.1f}% MDD {t_[nm]["s"][1]*100:.1f}% Sh {t_[nm]["s"][2]:.2f} ／ 0050 {t_[nm]["e"][0]*100:.1f}% {t_[nm]["e"][1]*100:.1f}% {t_[nm]["e"][2]:.2f}；日贏 {t_[nm]["beat"]*100:.0f}%')
P(f'環境表與 results.json 最大差 {rw:.2e}')
t_ = rtab(navs['REF_M52'], *OOS); P(f'  REF_M52 樣本外多頭 {t_["bull"]["s"][0]*100:.1f}% 對 0050 {t_["bull"]["e"][0]*100:.1f}%')
# ---- 財報替代、逐年、SURGE
ra = L.run(D, F, L.score_of(F, sp, rsm, gr='GF'), sp['N'], sp['reb'], L.EXPO[sp['E']])
P('財報替代 訓練', L.st(ra['nav'], *TR), '樣本外', L.st(ra['nav'], *OOS))
yr = lambda nv: (lambda y: y.pct_change().dropna())(pd.concat([pd.Series([nv.iloc[0]], [nv.index[0]]), nv.resample('YE').last()]))
yy = pd.DataFrame({'frozen': yr(navs[pick]), 'e50': yr(E50)}); yy.index = yy.index.year
P('逐年（%）：', (yy * 100).round(2).to_dict('index'))
sg = pd.read_csv(L.AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC']
a = navs[pick].pct_change(); b = sg.reindex(a.index).pct_change()
P('SURGE 相關：', {w_: round(pd.concat([a, b], axis=1).loc[pd.Period(ab[0], 'M').start_time:pd.Period(ab[1], 'M').end_time].dropna().corr().iloc[0, 1], 4) for w_, ab in (('train', TR), ('oos', OOS), ('full', FULL))})
# 家族中位數、全格掃描
oo = tab[tab.win == 'oos'].set_index('cell')
for fam in ('G1', 'G2', 'G3', 'G4', 'G5'):
    x = oo[oo.fam == fam]; P(f'  {fam} 樣本外中位數 Sharpe {x.sharpe.median():.3f} 年化 {x.cagr.median()*100:.1f}% MDD {x.mdd.median()*100:.1f}%（{len(x)} 格）')
cc = oo[oo.fam != '']
k123 = cc[(cc.sharpe > sb['sharpe']) & (cc.mdd >= sb['mdd'] + .1) & (cc.cagr >= sb['cagr'] - .05)]
P(f'142 格樣本外 Sharpe > 0050：{int((cc.sharpe > sb["sharpe"]).sum())} 格 {list(cc.index[cc.sharpe > sb["sharpe"]])}；同時過 K1～K3：{len(k123)}')
trk = sorted(ELIG, key=lambda n: -shtr[n])[:20]
P('訓練前 20：', trk, '；含 TMVG 或 N10 者', sum(('TMVG' in n) or ('N10' in n) for n in trk))
P(f'完成 {time.time() - t_start:.0f} 秒')
pd.DataFrame({'frozen': navs[pick], 'frozen_x2': r2['nav'], 'E50': E50, 'frac': res[pick]['frac']}).to_csv(HERE / 'recompute_frozen_nav.csv.gz', compression='gzip')
