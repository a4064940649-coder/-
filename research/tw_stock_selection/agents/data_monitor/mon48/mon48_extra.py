#!/usr/bin/env python3
"""MON-48 重算 2：K1～K5、DSR、交易／切換／成本拆分、三環境、逐年、walk-forward、D4（含規模中性）、容量三版本、不變式檢查。
python3 -I -B mon48_extra.py > extra_stdout.txt。需先跑 mon48_recompute.py（讀 scratchpad 快取）。不 import 研究員程式。"""
import sys, json, pickle, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon48_lib as M  # noqa: E402

MIX = M.AG / 'mix04'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon48')
t_ = time.time()
D = M.load(); F = M.frozen_scores(D); EO = M.e50_open(D)
IDX = D['IDX']; t0 = int(np.where(IDX == M.T0)[0][0])
reg = M.regime(D['E50'])
res = pickle.load(open(SCR / 'main.pkl', 'rb'))['res']
R = json.load(open(MIX / 'results.json'))
e50 = pd.Series(D['E50'], IDX).iloc[t0:]; e50 = e50 / e50.iloc[0] * M.CAP0
lab = pd.Series(np.r_[1, reg[:-1]], index=IDX).iloc[t0:]
out = {}


def cmp(tag, mine, theirs, tol=1e-9):
    d = abs(mine - theirs) if (mine is not None and theirs is not None) else float('nan')
    flag = 'OK' if d <= tol else '差'
    print(f'  [{flag}] {tag}: 我 {mine:.6g}｜研究員 {theirs:.6g}｜差 {d:.2e}')
    return d


# ---------------------------------------------------------------- 1 K1～K4、DSR
print('== 1 判定與 DSR')
sb = M.st(e50, *M.OOS)
s1 = M.st(res['B4']['nav'], *M.OOS, nt=4745); s2 = M.st(res['B4__x2']['nav'], *M.OOS)
k1 = M.kchk(s1, sb); k2 = M.kchk(s2, sb)
print('  B4 嚴', {k: round(v, 5) for k, v in s1.items()}, k1)
print('  B4 ×2', {k: round(v, 5) for k, v in s2.items()}, k2)
print('  0050', {k: round(v, 5) for k, v in sb.items()})
print(f"  K2 細節：B4 MDD {s1['mdd']*100:.3f}% 對 0050 {sb['mdd']*100:.3f}%（深 {(sb['mdd']-s1['mdd'])*100:.3f} 點）；K3 門檻 {(sb['cagr']-0.05)*100:.3f}% 餘裕 {(s1['cagr']-sb['cagr']+0.05)*100:.3f} 點")
cmp('DSR N4745', s1['dsr'], R['verdict']['oos_strict']['dsr'])
cmp('DSR 保守 N4793', M.st(res['B4']['nav'], *M.OOS, nt=4793)['dsr'], R['verdict']['oos_strict']['dsr_conservative'])
print('  DSR 敏感度 N4739', round(M.st(res['B4']['nav'], *M.OOS, nt=4739)['dsr'], 5), '；B6 N4745', round(M.st(res['B6']['nav'], *M.OOS, nt=4745)['dsr'], 5))

# ---------------------------------------------------------------- 2 交易、切換、成本拆分
print('== 2 交易／切換／成本（依 PREREG 第八節定義；窗口以前一交易日為基期）')


def trep(r, a, b):
    nav = M.win(r['nav'], a, b); ix = nav.index[1:]; yrs = len(ix) / M.ANN; avg = float(nav.mean())
    pa, pb = pd.Period(a, 'M').start_time, pd.Period(b, 'M').end_time
    tr = r['trades']; tin = IDX[tr['t_in'].to_numpy()]
    x = tr[(tin >= pa) & (tin <= pb)]; pnl = x['proceeds'] - x['cost']
    cw = r['cost'].loc[ix].sum(); kd = r['kind'].loc[ix]
    csw = r['cost'].loc[ix][kd == 1].sum(); cq = r['cost'].loc[ix][kd == 2].sum()
    sw = r['sw']; sd = IDX[sw['t'].to_numpy().astype(int)]; nsw = int(((sd >= pa) & (sd <= pb)).sum())
    mr = r['nav'].resample('ME').last().pct_change(); me = e50.resample('ME').last().pct_change()
    mm = pd.concat([mr, me], axis=1).dropna().loc[pa:pb]
    pos = pnl[pnl > 0].sort_values(ascending=False)
    return dict(n_trades=len(x), win_rate=float((pnl > 0).mean()), avg_hold_days=float((x['t_out'] - x['t_in']).mean()),
                turnover_per_year=float(r['buy'].loc[ix].sum() / avg / yrs), cost_pct_nav_per_year=float(cw / avg / yrs * 100),
                switch_day_cost_pct_nav_per_year=float(csw / avg / yrs * 100), quarter_day_cost_pct_nav_per_year=float(cq / avg / yrs * 100),
                top10_share_of_pnl=float(pos.head(10).sum() / pnl.sum()), n_switch=nsw, switch_per_year=nsw / yrs,
                avg_stock_frac=float(r['fs'].loc[ix].mean()), avg_e50_frac=float(r['fe'].loc[ix].mean()), avg_subcash_frac=float(r['fsc'].loc[ix].mean()),
                avg_freecash_frac=float(r['ffc'].loc[ix].mean()), month_pos=float((mm.iloc[:, 0] > 0).mean()), month_beat_e50=float((mm.iloc[:, 0] > mm.iloc[:, 1]).mean()),
                n_months=len(mm), stock_cost_share=None)


rows = []
maxd = 0.0
for n in ['B1', 'B2', 'B3', 'B4', 'B5', 'B6', 'C_SEL']:
    for w, ab in M.WINS.items():
        m = trep(res[n], *ab)
        th = R['trade_stats'][n][w] if n in R['trade_stats'] else None
        row = dict(cell=n, win=w, **{k: v for k, v in m.items() if v is not None})
        if th:
            for k in m:
                if m[k] is not None and th.get(k) is not None:
                    maxd = max(maxd, abs(m[k] - th[k]))
        rows.append(row)
mx2 = trep(res['B4__x2'], *M.OOS)
for k in mx2:
    if mx2[k] is not None:
        maxd = max(maxd, abs(mx2[k] - R['x2_trade']['B4'][k]))
rows.append(dict(cell='B4__x2', win='oos', **{k: v for k, v in mx2.items() if v is not None}))
tdf = pd.DataFrame(rows); tdf.to_csv(HERE / 'trade_switch_cost_mine.csv', index=False)
print(f'  7 格×4 窗＋B4×2 樣本外，所有交易統計欄位與 results.json 最大差 {maxd:.2e}')
for n in ('B3', 'B4', 'B1', 'C_SEL'):
    a = tdf[(tdf.cell == n) & (tdf.win == 'train')].iloc[0]; b = tdf[(tdf.cell == n) & (tdf.win == 'oos')].iloc[0]
    print(f'  {n}：切換/年 {a.switch_per_year:.1f}／{b.switch_per_year:.1f}；成本 pp/年 {a.cost_pct_nav_per_year:.1f}／{b.cost_pct_nav_per_year:.1f}；'
          f'切換日 {a.switch_day_cost_pct_nav_per_year:.1f}／{b.switch_day_cost_pct_nav_per_year:.1f}；季換日 {a.quarter_day_cost_pct_nav_per_year:.1f}／{b.quarter_day_cost_pct_nav_per_year:.1f}；'
          f'換手 {b.turnover_per_year:.2f}；持有 {b.avg_hold_days:.1f}；筆數 {b.n_trades}；勝率 {b.win_rate:.3f}；前10 {b.top10_share_of_pnl:.3f}；月正 {b.month_pos:.3f}；月贏 {b.month_beat_e50:.3f}；切換次數 {b.n_switch}')
print(f'  B4×2 樣本外成本 {mx2["cost_pct_nav_per_year"]:.2f} pp/年；B4 嚴 成本占比 股票 {res["B4"]["scost"]/(res["B4"]["scost"]+res["B4"]["ecost"]):.3f}（全期 股票 {res["B4"]["scost"]/1e4:.0f} 萬、0050 {res["B4"]["ecost"]/1e4:.0f} 萬）')
for n in ('B3', 'B4', 'B6'):
    r = res[n]; sd = IDX[r['sw']['t'].to_numpy()]
    print(f'  {n} 切換次數 全期 {len(sd)}；訓練 {int(((sd >= "2008-01-01") & (sd <= "2016-12-31")).sum())}；樣本外 {int((sd >= "2019-04-01").sum())}；全期成本 {(r["scost"]+r["ecost"])/1e4:.0f} 萬元（股票 {r["scost"]/1e4:.0f}、0050 {r["ecost"]/1e4:.0f}）；'
          f'0050 交易 {len(r["elog"])} 筆')
sw4 = res['B4']['sw']; sd4 = pd.Series(IDX[sw4['t'].to_numpy()])
print('  B4 2019 年切換', int((sd4.dt.year == 2019).sum()), '；2019-05-20～06-11', int(((sd4 >= '2019-05-20') & (sd4 <= '2019-06-11')).sum()),
      '；2020 年', int((sd4.dt.year == 2020).sum()), '；2020-02-25～03-13', int(((sd4 >= '2020-02-25') & (sd4 <= '2020-03-13')).sum()))
nmw = {(1, 0): '選股', (.5, .5): '半半', (0, 1): '0050'}
seq = [nmw[tuple(x)] for x, d in zip(sw4['to'], sd4) if '2019-05-20' <= str(d.date()) <= '2019-06-11']
fr0 = [nmw[tuple(x)] for x, d in zip(sw4['from'], sd4) if '2019-05-20' <= str(d.date()) <= '2019-06-11'][:1]
print('  2019-05-20～06-11 序列：', '→'.join(fr0 + seq), '；交易日數', int(((IDX >= '2019-05-20') & (IDX <= '2019-06-11')).sum()))

# ---------------------------------------------------------------- 3 不變式（實作正確性，不依賴研究員程式）
print('== 3 不變式')
for n in ('B1', 'B3', 'B4', 'B6', 'C_SEL'):
    bl = res[n]['blog']; over = bl[bl['val'] > bl['lim'] * (1 + 1e-9)]
    print(f'  {n}：買進 {len(bl)} 筆，成交後市值÷上限 最大 {float((bl.val / bl.lim).max()):.4f}，超過 {len(over)} 筆')
r3 = res['B3']; nb = lab.iloc[1:] != 0
fs3 = r3['fs'].iloc[1:][nb]
print(f'  B3 前一日非多頭的 {int(nb.sum())} 日：收盤股票比例 >0.5% 的日數 {int((fs3 > 0.005).sum())}（跌停賣不掉／延後），0050 最大 {float(r3["fe"].abs().max()):.2e}')
r4 = res['B4']; l4 = lab.iloc[1:]
print(f'  B4 盤整日 0050 平均 {float(r4["fe"].iloc[1:][l4 == 1].mean()):.3f}、選股 {float(r4["fs"].iloc[1:][l4 == 1].mean()):.3f}；空頭日 0050 平均 {float(r4["fe"].iloc[1:][l4 == 2].mean()):.3f}、股票 >0.5% 日數 {int((r4["fs"].iloc[1:][l4 == 2] > 0.005).sum())}')
for n in ('B1', 'B4', 'B6'):
    r = res[n]; et = set(r['elog']['t']); miss = [t for t, fr_, to_ in zip(r['sw']['t'], r['sw']['from'], r['sw']['to']) if fr_[1] != to_[1] and D['EOK'][t] and t not in et]
    stop = [t for t in et if not D['EOK'][t]]
    print(f'  {n}：0050 目標改變的切換 {sum(1 for a, b in zip(r["sw"]["from"], r["sw"]["to"]) if a[1] != b[1])} 次，當日沒成交（非停牌）{len(miss)}；停牌日 0050 成交 {len(stop)}')
# 零成本對照（成本實扣）
r0 = M.mix04(D, F, M.CELLS['B4'], reg, EO, ck=0.0)
s0 = M.st(r0['nav'], *M.OOS)
print(f'  B4 零成本樣本外 {s0["cagr"]*100:.2f}%／{s0["mdd"]*100:.1f}%／{s0["sharpe"]:.3f}（嚴 {s1["cagr"]*100:.2f}%）；全期終值 零成本 {r0["nav"].iloc[-1]/1e6:.1f} 百萬 對 嚴 {res["B4"]["nav"].iloc[-1]/1e6:.1f} 百萬')

# ---------------------------------------------------------------- 4 三環境、逐年
print('== 4 三環境（第 t 日歸 t−1 收盤環境）與逐年')


def rt(nav, a, b):
    x = M.win(nav, a, b); r = x.pct_change().dropna(); g = lab.reindex(r.index); rb = e50.reindex(x.index).pct_change().dropna()
    o = {}
    for c, nmc in enumerate(('bull', 'range', 'bear')):
        rr = r[g == c]; rbb = rb[g == c]
        o[nmc] = dict(days=len(rr), cagr=M.ann_of(rr), e50=M.ann_of(rbb), mdd=float((lambda g: (g / np.maximum.accumulate(g) - 1).min())(np.r_[1.0, np.cumprod(1 + rr.to_numpy())])))
    return o


md = 0.0; reg_rows = []
for n in ('B4', 'B1', 'B2', 'B3', 'B5', 'B6', 'C_SEL'):
    for w in ('train', 'oos', 'full'):
        o = rt(res[n]['nav'], *M.WINS[w])
        for c in o:
            th = R['regime'][n][w][c]
            md = max(md, abs(o[c]['cagr'] - th['strat']['cagr']), abs(o[c]['e50'] - th['e50']['cagr']), abs(o[c]['mdd'] - th['strat']['mdd']), abs(o[c]['days'] - th['days']))
            reg_rows.append(dict(cell=n, win=w, regime=c, **o[c]))
pd.DataFrame(reg_rows).to_csv(HERE / 'regime_mine.csv', index=False)
print(f'  7 格×3 窗×3 環境 年化／0050／MDD／天數 與 results.json 最大差 {md:.2e}')
for w in ('train', 'oos'):
    for c in ('bull', 'range', 'bear'):
        v = {n: rt(res[n]['nav'], *M.WINS[w])[c] for n in ('C_SEL', 'B3', 'B4', 'B6')}
        print(f'  {w} {c} {v["C_SEL"]["days"]} 日：C_SEL {v["C_SEL"]["cagr"]*100:.1f}｜B3 {v["B3"]["cagr"]*100:.1f}｜B4 {v["B4"]["cagr"]*100:.1f}｜B6 {v["B6"]["cagr"]*100:.1f}｜0050 {v["B4"]["e50"]*100:.1f}')
# B3 盤整日拆解：切換日 vs 非切換日
for w in ('train', 'oos'):
    x = M.win(res['B3']['nav'], *M.WINS[w]); r = x.pct_change().dropna(); g = lab.reindex(r.index); kd = res['B3']['kind'].reindex(r.index)
    for c, nmc in ((1, '盤整'), (2, '空頭')):
        a = r[(g == c) & (kd == 1)]; b = r[(g == c) & (kd != 1)]
        print(f'  B3 {w} {nmc}日：切換日 {len(a)} 天 累積 {float(np.prod(1+a)-1)*100:.1f}%；非切換日 {len(b)} 天 年化 {M.ann_of(b)*100:.1f}%（累積 {float(np.prod(1+b)-1)*100:.1f}%）')
yy = {}
for n in ('B4', 'B3', 'C_SEL', 'E50'):
    nv = e50 if n == 'E50' else res[n]['nav']
    y = nv.resample('YE').last(); y = pd.concat([pd.Series([nv.iloc[0]], index=[nv.index[0]]), y]).pct_change().dropna()
    yy[n] = {str(d.year): float(v) for d, v in y.items()}
dy = max(abs(yy[n][k] - R['yearly'][n][k]) for n in yy for k in yy[n])
print(f'  逐年 4 列×19 年與 results.json 最大差 {dy:.2e}')
print('  2019～2026（B4／B3／C_SEL／0050 %）：', '；'.join(f"{k} {yy['B4'][k]*100:.1f}/{yy['B3'][k]*100:.1f}/{yy['C_SEL'][k]*100:.1f}/{yy['E50'][k]*100:.1f}" for k in map(str, range(2019, 2027))))
print('  B4 贏 0050 的年份（2019～2026）：', [k for k in map(str, range(2019, 2027)) if yy['B4'][k] > yy['E50'][k]])

# ---------------------------------------------------------------- 5 walk-forward
print('== 5 walk-forward')
navs = {n: res[n]['nav'] for n in M.SELECTABLE}
prev = None; parts = []; wrows = []
for Y in range(2012, 2027):
    a = {n: M.st(navs[n], '2008-01', f'{Y-1}-12')['sharpe'] for n in M.SELECTABLE}
    t3 = sorted(M.SELECTABLE, key=lambda n: (-a[n], n))[:3]
    b = {n: M.st(navs[n], f'{Y-2}-01', f'{Y-1}-12')['sharpe'] for n in t3}
    pk = sorted(t3, key=lambda n: (-b[n], n))[0]
    nv = navs[pk]; r = nv.pct_change().loc[str(Y)].to_numpy().copy()
    if pk != prev:
        r[0] = (1 + r[0]) * (1 - 0.012) - 1
    parts.append(pd.Series(r, nv.loc[str(Y)].index))
    re_ = e50.pct_change().loc[str(Y)]
    wrows.append(dict(year=Y, pick=pk, switched=pk != prev, ret=float(np.prod(1 + r) - 1), e50=float(np.prod(1 + re_) - 1)))
    prev = pk
wr = pd.concat(parts); base = e50.index[e50.index < wr.index[0]][-1]
wnav = pd.concat([pd.Series([1.0], [base]), pd.Series(np.cumprod(1 + wr.to_numpy()), wr.index)])
wdf = pd.DataFrame(wrows); wdf.to_csv(HERE / 'wf_mine.csv', index=False)
dd = max(abs(x['ret'] - y['ret']) for x, y in zip(wrows, R['wf']['years'])); same = all(x['pick'] == y['pick'] for x, y in zip(wrows, R['wf']['years']))
ws_ = M.st(wnav, '2012-01', '2026-10')
print('  逐年選格相同', same, '；年報酬最大差', f'{dd:.2e}', '；選格', [x['pick'] for x in wrows])
print(f"  串接 {ws_['cagr']*100:.2f}%／{ws_['mdd']*100:.1f}%／{ws_['sharpe']:.3f}（研究員 {R['wf']['stitched']['cagr']*100:.2f}%／{R['wf']['stitched']['sharpe']:.3f}）；換格次數（含首年）{int(wdf.switched.sum())}；"
      f"贏 0050 年份 {[x['year'] for x in wrows if x['ret'] > x['e50']]}")
for n, nv in (('0050', e50), ('B4', res['B4']['nav']), ('C_SEL', res['C_SEL']['nav'])):
    s = M.st(nv, '2012-01', '2026-10'); print(f'  同期 {n} {s["cagr"]*100:.2f}%／{s["mdd"]*100:.1f}%／{s["sharpe"]:.3f}')

# ---------------------------------------------------------------- 6 D4
print('== 6 D4')
d4rows = []
for n in ('B4', 'C_SEL'):
    tr = res[n]['trades'].copy(); tr['pnl'] = tr['proceeds'] - tr['cost']
    ov = tr[IDX[tr['t_out'].to_numpy()] >= pd.Timestamp('2019-04-01')].sort_values('pnl', ascending=False)
    for k in (5, 10):
        ban = {}
        for _, x in ov.head(k).iterrows():
            ban.setdefault(int(x['j']), []).append((int(x['t_in']), int(x['t_out'])))
        rb = M.mix04(D, F, M.CELLS[n], reg, EO, ban=ban); s = M.st(rb['nav'], *M.OOS)
        th = R['d4'][n][f'ban_top{k}']
        codes = [str(D['COLS'][int(j)]) for j in ov.head(k)['j']]
        print(f'  {n} 禁前 {k}：{s["cagr"]*100:.2f}%／Sharpe {s["sharpe"]:.3f}（研究員 {th["oos"]["cagr"]*100:.2f}%／{th["oos"]["sharpe"]:.3f}；代號相同 {codes == th["codes"]}）；'
              f'名單 {codes}；含未平倉 {int((~ov.head(k)["closed"]).sum())} 筆')
        d4rows.append(dict(cell=n, ban=k, cagr=s['cagr'], sharpe=s['sharpe'], mdd=s['mdd'], codes=' '.join(codes)))
    tro = tr[IDX[tr['t_in'].to_numpy()] >= pd.Timestamp('2019-04-01')]
    rr = (tro['proceeds'] / tro['cost'] - 1).sort_values(ascending=False)
    sn = float(rr.head(10).clip(lower=0).sum() / rr.sum())
    trc = tro[tro['closed']]; rrc = (trc['proceeds'] / trc['cost'] - 1).sort_values(ascending=False)
    snc = float(rrc.head(10).clip(lower=0).sum() / rrc.sum())
    yuan = tro['pnl'].sort_values(ascending=False); sy = float(yuan.head(10).sum() / yuan.sum())
    print(f'  {n} 規模中性（樣本外進場 {len(tro)} 段、其中未平倉 {int((~tro["closed"]).sum())}）前 10 占比 {sn*100:.1f}%（研究員 {R["d4"][n]["top10_share_return_basis"]*100:.1f}%）；'
          f'只計已平倉 {snc*100:.1f}%；元口徑（樣本外進場）{sy*100:.1f}%')
    d4rows.append(dict(cell=n, ban='size_neutral_top10', cagr=sn, sharpe=snc, mdd=sy, codes=''))
pd.DataFrame(d4rows).to_csv(HERE / 'd4_mine.csv', index=False)

# ---------------------------------------------------------------- 7 容量三版本
print('== 7 容量三版本')
caprows = []; capres = {}
for n in ('B4', 'C_SEL', 'B3'):
    for tag, kw in (('formal', {}), ('nocap', dict(cap_pct=np.inf)), ('acct1m', dict(capital=1e6))):
        r = res[n] if tag == 'formal' else M.mix04(D, F, M.CELLS[n], reg, EO, **kw)
        capres[(n, tag)] = r
        ix = M.win(r['nav'], *M.OOS).index[1:]; s = M.st(r['nav'], *M.OOS); th = R['capacity'][n][tag]
        row = dict(cell=n, ver=tag, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], stock=float(r['fs'].loc[ix].mean()), e50=float(r['fe'].loc[ix].mean()),
                   subcash=float(r['fsc'].loc[ix].mean()), freecash=float(r['ffc'].loc[ix].mean()))
        d = max(abs(row['cagr'] - th['oos']['cagr']), abs(row['mdd'] - th['oos']['mdd']), abs(row['sharpe'] - th['oos']['sharpe']), abs(row['stock'] - th['avg_stock_frac']),
                abs(row['e50'] - th['avg_e50_frac']), abs(row['subcash'] - th['avg_subcash_frac']), abs(row['freecash'] - th['avg_freecash_frac']))
        row['maxdiff_vs_results'] = d; caprows.append(row)
        print(f'  {n} {tag}：{s["cagr"]*100:.2f}%／{s["mdd"]*100:.2f}%／{s["sharpe"]:.3f} 股票 {row["stock"]:.3f} 0050 {row["e50"]:.3f} 子帳戶現金 {row["subcash"]:.3f} 自由現金 {row["freecash"]:.3f}（與 results 最大差 {d:.1e}）')
pd.DataFrame(caprows).to_csv(HERE / 'capacity_mine.csv', index=False)
cp = {(r_['cell'], r_['ver']): r_ for r_ in caprows}
print(f"  拆解 B4：擇時 {(cp[('B4','nocap')]['mdd']-cp[('C_SEL','nocap')]['mdd'])*100:.2f} 點、閒置現金 {(cp[('B4','formal')]['mdd']-cp[('B4','nocap')]['mdd'])*100:.2f} 點、無上限比 0050 {(cp[('B4','nocap')]['mdd']-sb['mdd'])*100:.2f} 點")
print(f"  拆解 B3：擇時 {(cp[('B3','nocap')]['mdd']-cp[('C_SEL','nocap')]['mdd'])*100:.2f} 點、閒置現金 {(cp[('B3','formal')]['mdd']-cp[('B3','nocap')]['mdd'])*100:.2f} 點")
oos0 = M.win(res['B4']['nav'], *M.OOS).index[0]
print(f"  樣本外起點（{oos0.date()} 收盤）淨值：B4 {res['B4']['nav'].loc[oos0]/1e4:.0f} 萬、C_SEL {res['C_SEL']['nav'].loc[oos0]/1e4:.0f} 萬、B3 {res['B3']['nav'].loc[oos0]/1e4:.0f} 萬；"
      f"期末 B4 {res['B4']['nav'].iloc[-1]/1e4:.0f} 萬、C_SEL {res['C_SEL']['nav'].iloc[-1]/1e4:.0f} 萬")
for n in ('B4', 'C_SEL'):
    o = rt(capres[(n, 'nocap')]['nav'], *M.OOS)
    print(f"  無上限 {n} 樣本外 多頭日 {o['bull']['cagr']*100:.1f}%、盤整 {o['range']['cagr']*100:.1f}%、空頭 {o['bear']['cagr']*100:.1f}%")

# ---------------------------------------------------------------- 8 K5（48 次）
print('== 8 K5 鄰近定義（我的引擎重跑 48 次）')
k5t = pd.read_csv(MIX / 'k5_altdefs.csv'); krow = []; mk = 0.0
for ma, rl in M.ALT:
    ra = M.regime(D['E50'], ma, rl)
    for n in M.SELECTABLE:
        s = M.st(M.mix04(D, F, M.CELLS[n], ra, EO)['nav'], *M.OOS); kk = M.kchk(s, sb)
        bf = float((ra[t0:][(IDX[t0:] >= '2019-04-01') & (IDX[t0:] <= '2026-10-31')] == 0).mean())
        th = k5t[(k5t.ma == ma) & (k5t.rl == rl) & (k5t.cell == n)].iloc[0]
        mk = max(mk, abs(s['cagr'] - th.cagr), abs(s['mdd'] - th.mdd), abs(s['sharpe'] - th.sharpe), abs(bf - th.bull_frac_oos))
        agree = (bool(th.K1) == kk['K1']) and (bool(th.K2) == kk['K2']) and (bool(th.K3) == kk['K3'])
        krow.append(dict(ma=ma, rl=rl, cell=n, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], bull_frac_oos=bf, **kk, K123=all(kk.values()), agree=agree))
kdf = pd.DataFrame(krow); kdf.to_csv(HERE / 'k5_mine.csv', index=False)
print(f'  48 列 年化／MDD／Sharpe／多頭占比 與 k5_altdefs.csv 最大差 {mk:.2e}；K 旗標全同 {bool(kdf.agree.all())}')
for n in M.SELECTABLE:
    x = kdf[kdf.cell == n]
    print(f'  {n}：K1 {int(x.K1.sum())}/8 K2 {int(x.K2.sum())}/8 K3 {int(x.K3.sum())}/8 K1～K3 {int(x.K123.sum())}/8')
x = kdf[kdf.cell == 'B4']
print('  B4 各定義年化', {f'{a}/{b}': round(c * 100, 2) for a, b, c in zip(x.ma, x.rl, x.cagr)}, '；K3 門檻', round((sb['cagr'] - .05) * 100, 3))
x = kdf[(kdf.cell == 'B3') & kdf.K2]
print('  B3 K2 成立的定義', [(int(a), int(b), round(c * 100, 1), round(d * 100, 1)) for a, b, c, d in zip(x.ma, x.rl, x.mdd, x.cagr)])
x = kdf[(kdf.cell == 'B6')]
print('  B6 K1 成立', int(x.K1.sum()), '/8；K2', int(x.K2.sum()), '/8')

# ---------------------------------------------------------------- 9 目前環境
last = len(IDX) - 1; k = last
while k > 0 and reg[k - 1] == reg[last]:
    k -= 1
print('== 9 目前環境', IDX[last].date(), ['bull', 'range', 'bear'][reg[last]], '自', IDX[k].date(), '共', last - k + 1, '日')
rd = {w: {c: int((lab[(lab.index >= pd.Period(a, 'M').start_time) & (lab.index <= pd.Period(b, 'M').end_time)] == i).sum()) for i, c in enumerate(('bull', 'range', 'bear'))} for w, (a, b) in M.WINS.items()}
rs_ = pd.Series(reg, IDX)
nc = {w: int((rs_[(IDX >= pd.Period(a, 'M').start_time) & (IDX <= pd.Period(b, 'M').end_time)].diff().fillna(0) != 0).sum()) for w, (a, b) in M.WINS.items()}
print('  環境日數', rd, '（研究員', R['meta']['regime_days'], '）；改變次數', nc, '（研究員', R['meta']['regime_changes'], '）')
print('完成', round(time.time() - t_, 1), '秒')
