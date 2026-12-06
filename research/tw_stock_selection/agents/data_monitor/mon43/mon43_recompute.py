# -*- coding: utf-8 -*-
"""MON-43 獨立重算 NEW-09（PP-01）。不 import 研究員任何程式（pplib／run／talib_orig_copy／longlib）；資料層 mon43_panel.py 自寫。
用法：cd agents/data_monitor/mon43 && python3 -I -B mon43_recompute.py
做：6 主格嚴成本、FIRST_H20 成本×2／零成本／閒置定存、ALL_H60 成本×2；逐日淨值與交易對正式檔；選格、K1～K5、DSR（自寫，N＝4570）、
    D4 四組、容量 2 組、同池對照、SURGE 相關、七段空頭、逐年。輸出 recompute_stdout.txt（tee）、recompute_nav.csv、recompute_trades_FIRST_H20.csv、
    recompute_summary_json.txt。"""
import sys, json, math, time
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon43_panel as MP  # noqa: E402  （監控員自寫）

N9 = MP.N9
FEE, TAX, MINF, XS, TAXE = 0.001425 * 0.28, 0.003, 20.0, 0.003, 0.001
CELLS = {'ALL_H20': ('new12', 20), 'ALL_H60': ('new12', 60), 'ALL_H120': ('new12', 120),
         'FIRST_H20': ('first36', 20), 'FIRST_H60': ('first36', 60), 'FIRST_H120': ('first36', 120)}
W = {'train': ('2008-01', '2019-03'), 'valid': ('2019-04', '2026-10'), 'full': ('2008-01', '2026-10')}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
NT = 4570


def etick(p):
    return 0.01 if p < 50 else 0.05


def entries(D, K, cell):
    flag, H = CELLS[cell]
    k = K[K[flag]]
    k = k[D['POOL'][k.te.to_numpy() - 1, k.j.to_numpy()]]
    return [dict(j=int(r.j), cid=r.case_id, t=int(r.te), H=H) for r in k.itertuples()]


def run(D, E, cm=1.0, capital=1e7, idle='e50', ban=None, slots=10):
    IDX, T = D['IDX'], D['T']
    O, C, R, REF, A, L, LU, LD = D['O'], D['CFF'], D['R'], D['REF'], D['A'], D['LISTED'], D['LU'], D['LD']
    fee, tax, minf, xs, tE = FEE * cm, TAX * cm, MINF * cm, XS * cm, TAXE * cm
    t0 = int(np.searchsorted(IDX.values, np.datetime64('2007-12-31')))
    odd = int(np.searchsorted(IDX.values, np.datetime64('2020-10-26')))
    A20 = pd.DataFrame(np.nan_to_num(A, nan=0.0)).rolling(20, min_periods=1).mean().to_numpy()
    use50 = idle == 'e50'
    cash = 0.0 if use50 else float(capital); v50 = float(capital) if use50 else 0.0
    pos = {}; nav = np.full(T, np.nan); nav[t0] = capital; log = []; done = set()
    byday = {}
    for e in E:
        byday.setdefault(e['t'], []).append(e)
    st = dict(buy=0.0, cost=0.0, frac=0.0, blk_cap=0)
    for t in range(t0 + 1, T):
        po = D['E50raw'][t]; po = po if np.isfinite(po) and po > 0 else 100.0
        s50 = 0.5 * cm * etick(po) / po
        if use50:
            v50 *= D['E50O'][t] / D['E50C'][t - 1]
        sold = set()
        for j in list(pos):
            p = pos[j]
            if not L[t:, j].any():
                cash += p['v']; log.append((j, p['cid'], p['e'], t, p['cost'], p['proc'] + p['v'], 'delist'))
                del pos[j]; sold.add(j); continue
            if not p['flag']:
                continue
            o = O[t, j]
            if not (o > 0) or o <= LD[t, j] + 1e-9:
                continue
            vo = p['v'] * o / REF[t, j]; fr = 1.0
            if np.isfinite(A[t, j]) and vo > 0.05 * A[t, j]:
                fr = 0.05 * A[t, j] / vo
            sl = 0.5 * cm * float(tick1(o)) / o + xs
            g = vo * fr * (1 - sl); f = max(minf, g * fee) if fee > 0 else 0.0; tx = g * tax
            net = max(g - f - tx, 0.0)
            cash += net; sold.add(j); st['cost'] += f + tx + vo * fr * sl
            if fr >= 1.0:
                log.append((j, p['cid'], p['e'], t, p['cost'], p['proc'] + net, 'time')); del pos[j]
            else:
                p['proc'] += net; p['v'] *= 1 - fr
        cand = [e for e in byday.get(t, []) if e['cid'] not in done]
        if cand:
            cand.sort(key=lambda e: (e['t'], -A20[t - 1, e['j']], e['cid']))
            free = slots - len(pos)
            eq = cash + v50 + sum(p['v'] * (O[t, j2] / REF[t, j2] if O[t, j2] > 0 else 1.0) for j2, p in pos.items())
            tgt = eq / slots
            av = cash + v50 * (1 - s50 - fee - tE) if use50 else cash
            for e in cand:
                j = e['j']
                if j in pos or j in sold or (ban is not None and (j, t) in ban) or free <= 0:
                    continue
                o = O[t, j]
                if not (o > 0) or o >= LU[t, j] - 1e-9:
                    continue
                sl = 0.5 * cm * float(tick1(o)) / o + xs; px = o * (1 + sl)
                sh = int(min(tgt, av) / (px * (1 + fee)))
                if t < odd:
                    sh = sh // 1000 * 1000
                if sh <= 0:
                    continue
                if np.isfinite(A[t, j]):
                    mx = int(0.05 * A[t, j] / o)
                    if t < odd:
                        mx = mx // 1000 * 1000
                    if sh > mx:
                        sh = mx; st['blk_cap'] += 1
                        if sh <= 0:
                            continue
                f = max(minf, sh * px * fee) if fee > 0 else 0.0
                cst = sh * px + f
                if cst > av + 1e-6:
                    continue
                av -= cst; cash -= cst; st['buy'] += sh * o; st['cost'] += f + sh * o * sl
                pos[j] = dict(v=sh * o, e=t, cid=e['cid'], cost=cst, flag=False, proc=0.0, new=True, H=e['H'])
                done.add(e['cid']); free -= 1
        if use50:
            k50 = s50 + fee + tE
            if cash < 0:
                g = -cash / (1 - k50); v50 -= g; st['cost'] += g * k50; cash = 0.0
            elif cash > 0:
                v50 += cash * (1 - s50 - fee); st['cost'] += cash * (s50 + fee); cash = 0.0
            v50 *= D['E50C'][t] / D['E50O'][t]
        elif idle == 'dep' and cash > 0:
            cash *= 1 + D['RATE'][t]
        tot = 0.0
        for j, p in pos.items():
            p['v'] = p['v'] * (C[t, j] / O[t, j]) if p['new'] else p['v'] * (1 + R[t, j]); p['new'] = False
            tot += p['v']
        nav[t] = v50 + cash + tot; st['frac'] += tot / nav[t]
        for j, p in pos.items():
            if not p['flag'] and t - p['e'] + 1 >= p['H']:
                p['flag'] = True
    for j, p in pos.items():
        log.append((j, p['cid'], p['e'], T - 1, p['cost'], p['proc'] + p['v'], 'open_end'))
    lg = pd.DataFrame(log, columns=['j', 'case_id', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why'])
    lg['ret'] = lg.proceeds / lg.cost - 1; lg['pnl'] = lg.proceeds - lg.cost
    lg['ent_date'] = IDX[lg.ent_t.to_numpy()]; lg['exit_date'] = IDX[lg.exit_t.to_numpy()]
    lg['code'] = D['COLS'][lg.j.to_numpy()]
    st['avg_frac'] = st['frac'] / (T - 1 - t0)
    return pd.Series(nav[t0:], index=IDX[t0:]), lg, st


def tick1(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def dsr(sr_ann, n, nt, sk, ku, srv=0.25):
    nd = NormalDist(); sr = sr_ann / math.sqrt(245)
    v = srv / 245; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / nt) + g * nd.inv_cdf(1 - 1 / (nt * math.e))) if nt > 1 else 0.0
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / den)


def win(nav, a, b, nt=NT):
    idx = nav.index
    w = idx[(idx >= pd.Period(a, 'M').to_timestamp()) & (idx <= pd.Period(b, 'M').to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    s = nav.loc[d0:w[-1]]; r = s.pct_change().iloc[1:]; n = len(r)
    g = float((1 + r).prod()); cagr = g ** (245 / n) - 1
    mdd = float((s / s.cummax() - 1).min()); sd = float(r.std(ddof=1)); sh = float(r.mean() / sd * math.sqrt(245))
    return dict(CAGR=cagr, MDD=mdd, sharpe=sh, dsr=dsr(sh, n, nt, float(r.skew()), float(r.kurt() + 3)), n=n)


def tstats(lg, a, b):
    x = lg[(lg.ent_date >= pd.Period(a, 'M').to_timestamp()) & (lg.ent_date <= pd.Period(b, 'M').to_timestamp(how='end'))]
    tot = float(x.pnl.sum()); top = float(x.pnl.sort_values(ascending=False).head(10).sum())
    return dict(n=len(x), win=float((x.ret > 0).mean()), mean=float(x.ret.mean()), median=float(x.ret.median()), tot=tot, top10=top,
                share=top / tot if tot > 0 else float('nan'), ret_sum=float(x.ret.sum()))


def bears(nav):
    o = {}
    for k, (a, b) in BEARS.items():
        s = nav.loc[a:b]; o[k] = (float((s / s.cummax() - 1).min()), float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def main():
    t1 = time.time()
    out = []
    def P(*a):
        s = ' '.join(str(x) for x in a); print(s, flush=True); out.append(s)
    D = MP.build()
    EV, K = MP.events(D)
    P(f'日曆 {D["T"]} 日 {D["IDX"][0].date()}～{D["IDX"][-1].date()}；含 2025-06-11 {pd.Timestamp("2025-06-11") in D["IDX"]}；面板 {D["O"].shape}；來源列數 {D["nsrc"]}')
    P(f'參考價異常改用前收 {D["n_bad"]}；事件 {len(EV)} 對到面板 {len(K)}；股池平均檔數 {D["POOL"].sum(1).mean():.1f}；處置格 {int(D["X"].sum())}；全額交割格 {int(D["FDX"].sum())}')
    off = pd.read_csv(N9 / 'nav_main.csv.gz', index_col=0, parse_dates=True)
    toff = pd.read_csv(N9 / 'trades_all_cells.csv.gz', parse_dates=['ent_date', 'exit_date'], dtype={'code': str})
    res = json.load(open(N9 / 'results.json'))
    e50 = pd.Series(1e7 * D['E50C'] / D['E50C'][int(np.searchsorted(D['IDX'].values, np.datetime64('2007-12-31')))], index=D['IDX']).loc['2007-12-31':]
    P('0050', {k: (round(win(e50, *w)['CAGR'] * 100, 4), round(win(e50, *w)['MDD'] * 100, 3)) for k, w in W.items()},
      '對正式 e50 欄最大相對差', f'{(e50 / off.e50 - 1).abs().max():.2e}')
    navs, logs, ents, summ = {}, {}, {}, {}
    def cmp(tag, nav, col):
        rel = (nav / off[col].reindex(nav.index) - 1).abs().max(); return f'{rel:.2e}'
    for cell in CELLS:
        E = entries(D, K, cell); ents[cell] = E
        nav, lg, st = run(D, E); navs[(cell, 1.0)] = nav; logs[cell] = lg
        o = toff[toff.cell == cell]
        m = lg.merge(o, on='case_id', how='outer', suffixes=('', '_o'), indicator=True)
        both = m[m._merge == 'both']
        nd = int((both.ent_date != both.ent_date_o).sum() + (both.exit_date != both.exit_date_o).sum())
        r = {k: win(nav, *w) for k, w in W.items()}; ts = {k: tstats(lg, *w) for k, w in W.items()}
        summ[cell] = dict(win=r, trades=ts, n_eligible=len(E), avg_frac=st['avg_frac'], buy=st['buy'], cost=st['cost'], avgnav=float(nav.mean()))
        rv = res['cells'][cell]
        P(f'[{cell}] 合格 {len(E)}（正式 {rv["n_entries_eligible"]}）；淨值最大相對差 {cmp(cell, nav, cell + "_strict")}；交易 {len(lg)}／正式 {len(o)}，'
          f'只在一邊 {int((m._merge != "both").sum())}，進出日不同 {nd}，報酬最大差 {(both.ret - both.ret_o).abs().max():.1e}，損益最大差 {(both.pnl - both.pnl_o).abs().max():.2e}')
        P(f'    訓練 {r["train"]["CAGR"]*100:.4f}%／MDD {r["train"]["MDD"]*100:.2f}%／Sh {r["train"]["sharpe"]:.4f}／交易 {ts["train"]["n"]}；'
          f'驗證 {r["valid"]["CAGR"]*100:.4f}%／MDD {r["valid"]["MDD"]*100:.2f}%／Sh {r["valid"]["sharpe"]:.4f}／DSR {r["valid"]["dsr"]:.4f}／交易 {ts["valid"]["n"]}；'
          f'全期 {r["full"]["CAGR"]*100:.4f}%／MDD {r["full"]["MDD"]*100:.2f}%；平均股票部位 {st["avg_frac"]*100:.2f}%；'
          f'年周轉 {st["buy"] / nav.mean() / (len(nav) / 245):.3f}；成本/淨值/年 {st["cost"] / nav.mean() / (len(nav) / 245) * 100:.3f}%')
    for cell, cm, col in (('FIRST_H20', 2.0, 'sel_x2'), ('FIRST_H20', 0.0, 'sel_zero'), ('ALL_H60', 2.0, None), ('ALL_H20', 2.0, None), ('ALL_H20', 0.0, None)):
        nav, lg, st = run(D, ents[cell], cm=cm); navs[(cell, cm)] = nav
        rv = res['cells'][cell]['x2' if cm == 2.0 else 'zero']['valid']['CAGR']
        P(f'[{cell} 成本×{cm:g}] 驗證 {win(nav, *W["valid"])["CAGR"]*100:.4f}%（正式 {rv*100:.4f}%）全期 {win(nav, *W["full"])["CAGR"]*100:.4f}% '
          f'驗證 MDD {win(nav, *W["valid"])["MDD"]*100:.2f}%' + (f'；淨值最大相對差 {cmp(cell, nav, col)}' if col else ''))
    # 選格與判定
    el = [c for c in CELLS if summ[c]['trades']['train']['n'] >= 40]
    sel = sorted(el, key=lambda c: (-summ[c]['win']['train']['sharpe'], -summ[c]['win']['train']['CAGR']))[0]
    S = summ[sel]; bv = win(e50, *W['valid']); x2 = win(navs[(sel, 2.0)], *W['valid'])
    K1 = S['win']['valid']['CAGR'] > bv['CAGR']; K2 = x2['CAGR'] - bv['CAGR'] > 0; K3 = S['win']['valid']['MDD'] >= bv['MDD'] - 0.05
    K4 = S['win']['valid']['dsr'] >= 0.95; tv = S['trades']['valid']; K5 = tv['tot'] > 0 and np.isfinite(tv['share']) and tv['share'] <= 0.5
    P(f'選中 {sel}（訓練 Sharpe 排序：' + '、'.join(f'{c} {summ[c]["win"]["train"]["sharpe"]:.4f}' for c in sorted(CELLS, key=lambda c: -summ[c]["win"]["train"]["sharpe"])) + '）')
    P(f'K1 {K1}（{S["win"]["valid"]["CAGR"]*100:.4f}% vs {bv["CAGR"]*100:.4f}%）K2 {K2}（{x2["CAGR"]*100:.4f}%）K3 {K3}（{S["win"]["valid"]["MDD"]*100:.3f}% vs {bv["MDD"]*100:.3f}%）'
      f'K4 {K4}（DSR {S["win"]["valid"]["dsr"]:.4f}）K5 {K5}（損益 {tv["tot"]:,.2f}；前 10 {tv["top10"]:,.2f} 占 {tv["share"]*100:.3f}%；報酬率總和 {tv["ret_sum"]:.4f}）')
    P(f'選中格驗證交易 {tv["n"]} 勝率 {tv["win"]*100:.2f}% 平均 {tv["mean"]*100:.3f}% 中位 {tv["median"]*100:.3f}%；全期 {S["trades"]["full"]["n"]} 平均 {S["trades"]["full"]["mean"]*100:.3f}% 中位 {S["trades"]["full"]["median"]*100:.3f}%')
    lg = logs[sel]; lg.to_csv(HERE / 'recompute_trades_FIRST_H20.csv', index=False)
    lv = lg[lg.ent_date >= '2019-04-01']
    top10 = lv.sort_values('pnl', ascending=False).head(10)
    P('驗證前 10 大（新台幣）：' + '；'.join(f'{r.code} {r.ent_date.date()} {r.pnl:,.0f}' for r in top10.itertuples()))
    P(f'其餘 {tv["n"] - 10} 筆合計 {tv["tot"] - tv["top10"]:,.0f}')
    # 閒置定存
    nd_, ld_, sd_ = run(D, ents[sel], idle='dep'); navs[(sel, 'dep')] = nd_
    P(f'閒置定存：驗證 {win(nd_, *W["valid"])["CAGR"]*100:.4f}% MDD {win(nd_, *W["valid"])["MDD"]*100:.2f}% 全期 {win(nd_, *W["full"])["CAGR"]*100:.4f}% '
      f'平均股票部位 {sd_["avg_frac"]*100:.2f}%；淨值最大相對差 {cmp(sel, nd_, "sel_idle_dep")}')
    cash = pd.Series(1e7 * np.r_[1.0, np.cumprod(1 + D['RATE'][int(np.searchsorted(D['IDX'].values, np.datetime64('2007-12-31'))) + 1:])], index=e50.index)
    P(f'定存全期 {win(cash, *W["full"])["CAGR"]*100:.4f}%；對正式 cash 欄相對差 {(cash / off.cash - 1).abs().max():.2e}')
    # 容量
    for cap in (3e7, 1e8):
        nc, lc, sc = run(D, ents[sel], capital=cap)
        P(f'容量 {cap/1e6:.0f}M：驗證 {win(nc, *W["valid"])["CAGR"]*100:.4f}% 交易 {len(lc)} 少買 {sc["blk_cap"]} 平均股票部位 {sc["avg_frac"]*100:.2f}%')
    # D4
    for key in ('pnl', 'ret'):
        for n in (5, 10):
            top = lv.sort_values(key, ascending=False).head(n)
            ban = {(int(r.j), t) for r in top.itertuples() for t in range(int(r.ent_t), int(r.exit_t) + 1)}
            nb, lb, sb = run(D, ents[sel], ban=ban)
            inban = sum(1 for r in lb.itertuples() if (int(r.j), int(r.ent_t)) in ban)
            P(f'D4 禁前 {n}（{key}）：驗證 {win(nb, *W["valid"])["CAGR"]*100:.4f}% 全期 {win(nb, *W["full"])["CAGR"]*100:.4f}% 交易 {len(lb)} 禁買期內進場 {inban}；名單 {top.case_id.tolist()}')
    # 規模中性
    rr = lv.ret.sort_values(ascending=False)
    P(f'報酬率口徑：驗證報酬率總和 {lv.ret.sum():.4f}，前 10 {rr.head(10).sum():.4f}（總和 ≤0 → 占比無法計算）；全期前 10 新台幣占 '
      f'{lg.pnl.sort_values(ascending=False).head(10).sum() / lg.pnl.sum() * 100:.1f}%')
    # 七段空頭、逐年
    bs, be = bears(navs[(sel, 1.0)]), bears(e50)
    P('七段空頭（選中／0050 MDD、段報酬）：' + '；'.join(f'{k} {bs[k][0]*100:.1f}/{bs[k][1]*100:.1f} vs {be[k][0]*100:.1f}/{be[k][1]*100:.1f}' for k in BEARS))
    ns = navs[(sel, 1.0)]
    ys = ns.groupby(ns.index.year).last(); ye = e50.groupby(e50.index.year).last()
    yr = (ys / ys.shift(1).fillna(1e7) - 1) * 100; yb = (ye / ye.shift(1).fillna(1e7) - 1) * 100
    P('逐年對 0050（pp）：' + '、'.join(f'{y} {yr[y] - yb[y]:+.2f}' for y in yr.index))
    # 同池對照
    R = D['R']; Lg = np.log1p(np.clip(R, -0.99, None)); CL = np.vstack([np.zeros((1, R.shape[1])), np.cumsum(Lg, 0)])
    for cell in CELLS:
        H = CELLS[cell][1]; rows = []
        for e in ents[cell]:
            ts_ = e['t'] - 1; t1_ = min(e['t'] + H - 1, D['T'] - 1)
            cum = np.expm1(CL[t1_ + 1] - CL[ts_ + 1]); pool = D['POOL'][ts_]
            rows.append((D['IDX'][e['t']], cum[e['j']] - cum[pool].mean()))
        S_ = pd.DataFrame(rows, columns=['d', 'x'])
        s2 = []
        for k, (a, b) in W.items():
            z = S_[(S_.d >= pd.Period(a, 'M').to_timestamp()) & (S_.d <= pd.Period(b, 'M').to_timestamp(how='end'))]
            mm = z.groupby(z.d.dt.to_period('M')).x.mean()
            s2.append(f'{k} {z.x.mean()*100:.2f}%／{z.x.median()*100:.2f}%／{(z.x > 0).mean()*100:.1f}%／t {mm.mean() / (mm.std(ddof=1) / math.sqrt(len(mm))):.2f}')
        P(f'同池 {cell}：' + '；'.join(s2))
    # 相關
    sr = D['SURGE'].reindex(D['IDX']).pct_change()
    rs = ns.pct_change(); re = e50.pct_change()
    for k, w in W.items():
        m = (rs.index >= pd.Period(w[0], 'M').to_timestamp()) & (rs.index <= pd.Period(w[1], 'M').to_timestamp(how='end'))
        x = pd.concat([rs[m], sr.reindex(rs.index)[m], re[m]], axis=1).dropna()
        P(f'相關 {k}：選中 vs SURGE {x.iloc[:, 0].corr(x.iloc[:, 1]):.4f}；0050 vs SURGE {x.iloc[:, 2].corr(x.iloc[:, 1]):.4f}；超額 vs SURGE 超額 '
          f'{(x.iloc[:, 0] - x.iloc[:, 2]).corr(x.iloc[:, 1] - x.iloc[:, 2]):.4f}')
    x = pd.concat([nd_.pct_change(), sr.reindex(nd_.index)], axis=1).dropna()
    P(f'閒置定存版 vs SURGE 全期 {x.iloc[:, 0].corr(x.iloc[:, 1]):.4f}；6 格 vs SURGE 全期：' +
      '、'.join(f'{c} {pd.concat([navs[(c, 1.0)].pct_change(), sr], axis=1).dropna().corr().iloc[0, 1]:.4f}' for c in CELLS))
    nv = pd.DataFrame({f'{c}_{m}': s for (c, m), s in navs.items()})
    nv.to_csv(HERE / 'recompute_nav.csv', float_format='%.4f')
    json.dump({c: dict(win=v['win'], trades=v['trades'], n_eligible=v['n_eligible']) for c, v in summ.items()}, open(HERE / 'recompute_summary_json.txt', 'w'),
              ensure_ascii=False, indent=1, default=float)
    P(f'完成 {time.time() - t1:.0f}s')
    (HERE / 'recompute_stdout.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
