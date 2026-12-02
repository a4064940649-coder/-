#!/usr/bin/env python3
"""S111 主程式：①試算名單 vs 正式名單重疊率（k＝1、3、5、10、15）；②提前照試算買 E_k 對現行（20 條路徑）；③拆解。
先跑 step0.py（基準重現必須通過）。用法：python3 -I -B run.py → results.json"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s111lib as L
from s111lib import stlib
assert json.loads((HERE / 'step0.json').read_text())['acceptance']['pass'], '先通過 step0'
t00 = time.time()
P, U, RT = L.load()
D0, DE = P.IDX[P.t0], P.IDX[-1]
D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]
KS_OV = (1, 3, 5, 10, 15)
KS_SIM = (1, 3, 5, 10, 15)
E50 = pd.Series(P.E50[P.t0:], index=P.IDX[P.t0:])
e50_full, e50_19 = stlib.cagr(E50, D0, DE), stlib.cagr(E50, D19, DE)
O, C, R, REF = P.O, P.CF, P.R, P.REF


def wret(j, a, b):
    """a 日開盤買、b 日開盤賣的含息毛報酬（同引擎估值：開→收 C/O，之後 ×(1＋R)，賣在 O/REF）。"""
    g = C[a, j] / O[a, j] if (np.isfinite(O[a, j]) and O[a, j] > 0 and np.isfinite(C[a, j])) else 1.0
    if b - 1 >= a + 1:
        r = R[a + 1:b, j]; g *= float(np.prod(1 + np.nan_to_num(r)))
    ob = O[b, j] / REF[b, j] if (b < P.T and np.isfinite(O[b, j]) and O[b, j] > 0 and np.isfinite(REF[b, j]) and REF[b, j] > 0) else 1.0
    return g * ob - 1


def w50(a, b):
    return float(P.E50O[min(b, P.T - 1)] / P.E50O[a] - 1)


def preview_plan(S, k):
    """每個正式訊號月 → 試算列 (d, m_used, tgt, o_ma, s)。d 必須晚於前一個正式訊號列與 t0。"""
    info = sorted(S['info'], key=lambda x: x['k'])
    out = []; skipped = []
    prev = P.t0
    for x in info:
        k0 = x['k']
        if k0 <= P.t0:
            prev = max(prev, k0); continue
        d = k0 - k
        if d <= prev:
            skipped.append(x['month'])
        else:
            m = L.latest_month(RT, d)
            tgt, o_ma, s = L.preview_row(P, U, RT, m, d)
            out.append(dict(month=x['month'], k0=k0, d=d, m_used=str(m), tgt=tgt, o_ma=o_ma, s=s, off_tgt=sorted(np.flatnonzero(S['sig'][k0]).tolist()),
                            off_top20=set(np.flatnonzero(~S['X'][k0]).tolist())))
        prev = k0
    return out, skipped


def held_at(lg, t):
    """收盤 t 時持有的個股（引擎 log：ent_t ≤ t < exit_t）。"""
    m = (lg['ent_t'].to_numpy() <= t) & (lg['exit_t'].to_numpy() > t)
    m |= (lg['why'].to_numpy() == 'open_end') & (lg['ent_t'].to_numpy() <= t)
    return set(lg['j'].to_numpy()[m].tolist())


def ovl(A, B):
    """A＝試算、B＝正式。"""
    A, B = set(A), set(B); i = len(A & B); u = len(A | B)
    return dict(nA=len(A), nB=len(B), inter=i, jac=(i / u) if u else 1.0, recall=(i / len(B)) if B else np.nan, false=(len(A - B) / len(A)) if A else np.nan)


def summarize_ov(rows):
    df = pd.DataFrame(rows)
    def f(x):
        return dict(n_months=int(len(x)), avg_n_preview=float(x['nA'].mean()), avg_n_official=float(x['nB'].mean()),
                    jaccard_mean=float(x['jac'].mean()), jaccard_pooled=float(x['inter'].sum() / max((x['nA'] + x['nB'] - x['inter']).sum(), 1)),
                    recall_mean=float(x['recall'].mean()), recall_pooled=float(x['inter'].sum() / max(x['nB'].sum(), 1)),
                    false_mean=float(x['false'].mean()), false_pooled=float(1 - x['inter'].sum() / max(x['nA'].sum(), 1)),
                    pct_months_identical=float(((x['inter'] == x['nA']) & (x['inter'] == x['nB'])).mean()),
                    pct_months_jac_lt_half=float((x['jac'] < 0.5).mean()))
    return dict(all=f(df), since2019=f(df[df['date'] >= '2019-01-01']), before2019=f(df[df['date'] < '2019-01-01']))


def metrics(nav, lg, st):
    cost = st['fee'] + st['tax'] + st['slip'] + st['e50_cost']
    yrs = (DE - D0).days / 365.25
    return dict(full=stlib.cagr(nav, D0, DE), since2019=stlib.cagr(nav, D19, DE), maxdd=stlib.maxdd(nav, D0, DE), maxdd_2019=stlib.maxdd(nav, D19, DE),
                excess_full=stlib.cagr(nav, D0, DE) - e50_full, excess_2019=stlib.cagr(nav, D19, DE) - e50_19,
                n_positions=int(len(lg)), n_buy=int(st['n_buy']), n_sell=int((lg['why'] != 'open_end').sum()),
                cost_total=float(cost), cost_pct_avgnav_per_yr=float(cost / nav.mean() / yrs), final_nav=float(nav.iloc[-1]))


res = dict(meta=dict(note='描述性研究；不改規則、不計入試驗判定。E_k＝訊號日前 k 個交易日收盤試算（上一期已到齊營收＋當天股價）→ 隔天開盤照試算執行；訊號日照正式名單調整。'
                     'E_k＝試算的買與賣都做；E_k_buy＝只照試算買、不提前賣。', e50_full=e50_full, e50_since2019=e50_19))
# ---------------- ① 重疊率（主路徑 shift 0）
S0 = L.signal(P, U, RT, 0)
nav0, lg0, st0 = L.sim(P, S0, U)
assert abs(stlib.cagr(nav0, D19, DE) - L.TARGET['since2019']) < 1e-9
ov = {}; ov_new = {}; ov_t20 = {}; per_month = []; skipped_all = {}
for k in KS_OV:
    plan, sk = preview_plan(S0, k); skipped_all[k] = sk
    rows, rows_new, rows20 = [], [], []
    for p in plan:
        dd = str(P.IDX[p['k0']].date())
        rows.append(dict(date=dd, **ovl(p['tgt'], p['off_tgt'])))
        hd, hk = held_at(lg0, p['d']), held_at(lg0, p['k0'])
        nb_prev = set(p['tgt']) - hd; nb_off = set(p['off_tgt']) - hk
        rows_new.append(dict(date=dd, **ovl(nb_prev, nb_off)))
        # 試算買進的股票，訊號日落在哪：正式買進名單／只在前 20 名（續抱）／都不在（會被賣掉）
        rows20.append(dict(date=dd, n=len(p['tgt']), in_off=len(set(p['tgt']) & set(p['off_tgt'])), in_top20_only=len((set(p['tgt']) - set(p['off_tgt'])) & p['off_top20']),
                           out=len(set(p['tgt']) - p['off_top20']), same_rev_month=p['m_used'] == p['month']))
        if k in (5, 10):
            per_month.append(dict(k=k, signal_date=dd, preview_date=str(P.IDX[p['d']].date()), rev_used=p['m_used'], rev_official=p['month'],
                                  preview=[str(P.COLS[j]) for j in p['tgt']], official=[str(P.COLS[j]) for j in p['off_tgt']],
                                  preview_newbuy=[str(P.COLS[j]) for j in sorted(nb_prev)], official_newbuy=[str(P.COLS[j]) for j in sorted(nb_off)]))
    ov[k] = summarize_ov(rows); ov_new[k] = summarize_ov(rows_new)
    r2 = pd.DataFrame(rows20)
    ov_t20[k] = dict(n_preview_names=int(r2['n'].sum()), frac_in_official_buy=float(r2['in_off'].sum() / max(r2['n'].sum(), 1)),
                     frac_top20_only_kept=float(r2['in_top20_only'].sum() / max(r2['n'].sum(), 1)), frac_dropped_sold=float(r2['out'].sum() / max(r2['n'].sum(), 1)),
                     n_months=int(len(r2)), n_months_skipped=len(sk), n_months_preview_used_same_rev=int(r2['same_rev_month'].sum()))
res['overlap_target_lists'] = ov
res['overlap_new_buys_vs_baseline_holdings'] = ov_new
res['preview_names_fate_at_signal'] = ov_t20
pd.DataFrame(per_month).to_csv(HERE / 'per_month_lists.csv', index=False)
print('overlap done', round(time.time() - t00), flush=True)

# ---------------- ② 提前買 20 條路徑
paths = {}
keep_nav = {}
same_rev = {}
for s in L.SHIFTS:
    S = S0 if s == 0 else L.signal(P, U, RT, s)
    plans = {k: preview_plan(S, k)[0] for k in KS_SIM}
    for k in KS_SIM:
        same_rev[f'+{s}|E{k}'] = int(sum(p['m_used'] == p['month'] for p in plans[k]))
    for cap in L.CAPS:
        key = f'{int(cap/1e4)}萬|+{s}'
        nb, lb, sb = L.sim(P, S, U, cap=cap)
        paths[key] = {'CUR': metrics(nb, lb, sb)}
        for k in KS_SIM:
            rows = [(p['d'], p['tgt'], p['o_ma'], p['s']) for p in plans[k]]
            for nm, sell in ((f'E{k}', True), (f'E{k}_buy', False)):
                nv, lg, st = L.sim(P, L.with_preview(P, S, rows, sell=sell), U, cap=cap)
                paths[key][nm] = metrics(nv, lg, st)
                if s == 0 and cap == 1e6:
                    keep_nav[nm] = (nv, lg, st)
                del nv, lg, st
        if s == 0 and cap == 1e6:
            keep_nav['CUR'] = (nb, lb, sb)
        del nb, lb, sb
    print('shift', s, round(time.time() - t00), flush=True)
    if s:
        del S
    gc.collect()
variants = [v for v in paths['100萬|+0'] if v != 'CUR']
summ = {}
for v in ['CUR'] + variants:
    d = {}
    for mkey in ('full', 'since2019', 'maxdd', 'excess_2019', 'n_buy', 'cost_pct_avgnav_per_yr'):
        vals = np.array([paths[p][v][mkey] for p in paths])
        d[mkey + '_median'] = float(np.median(vals))
        if v != 'CUR':
            diff = vals - np.array([paths[p]['CUR'][mkey] for p in paths])
            d[mkey + '_diff_median'] = float(np.median(diff)); d[mkey + '_diff_min'] = float(diff.min()); d[mkey + '_diff_max'] = float(diff.max())
            d[mkey + '_n_better'] = int((diff > 0).sum())
    summ[v] = d
res['paths'] = paths
res['paths_summary'] = summ
summ0 = {}
for v in variants:
    ks = [p for p in paths if p.endswith('|+0')]
    summ0[v] = {m: dict(diff_median=float(np.median([paths[p][v][m] - paths[p]['CUR'][m] for p in ks])), diff_min=float(min(paths[p][v][m] - paths[p]['CUR'][m] for p in ks)),
                        diff_max=float(max(paths[p][v][m] - paths[p]['CUR'][m] for p in ks))) for m in ('full', 'since2019', 'maxdd')}
res['paths_summary_shift0_only_5paths'] = summ0
res['preview_used_new_revenue_months'] = same_rev

# ---------------- ③ 拆解（100 萬、shift 0）＋ 逐月實際差、逐年
nB, lB, sB = keep_nav['CUR']
decomp = {}
for k in (5, 10):
    plan = preview_plan(S0, k)[0]
    for nm, sell in ((f'E{k}', True), (f'E{k}_buy', False)):
        nE, lE, sE = keep_nav[nm]
        navE = nE.to_numpy(); navB = nB.to_numpy(); off = P.t0
        A, A2, Bv, Cv = [], [], [], []
        for p in plan:
            d, k0 = p['d'], p['k0']; base = navE[d - off]
            for r in lE[lE['sig_t'] == d].itertuples():
                if r.exit_t > k0 + 1 and r.j in p['off_tgt']:   # (a1) 正式名單也買：只差「早買那幾天」
                    g = r.cost * (wret(r.j, d + 1, k0 + 1) - w50(d + 1, k0 + 1))
                    A.append(dict(month=p['month'], code=str(P.COLS[r.j]), contrib=g / base, stock_win=wret(r.j, d + 1, k0 + 1), e50_win=w50(d + 1, k0 + 1)))
                elif r.exit_t > k0 + 1:                          # (a2) 不在正式買進名單但在前 20 名 → 續抱（現行根本不會持有）：整段持有對 0050
                    net = r.proceeds - r.cost - r.cost * w50(d + 1, min(r.exit_t, P.T - 1))
                    A2.append(dict(month=p['month'], code=str(P.COLS[r.j]), contrib=net / base, hold_days=int(r.exit_t - r.ent_t), why=r.why))
                else:                             # (b) 訊號日不在前 20 名 → 賣掉
                    net = r.proceeds - r.cost - r.cost * w50(d + 1, r.exit_t)
                    gross = r.cost * (wret(r.j, d + 1, r.exit_t) - w50(d + 1, r.exit_t))
                    Bv.append(dict(month=p['month'], code=str(P.COLS[r.j]), contrib=net / base, gross=gross / base, costdrag=(net - gross) / base,
                                   in_off_tgt=r.j in p['off_tgt']))
            if sell:                              # (c) 提前賣掉的舊持股
                for r in lE[(lE['exit_t'] == d + 1) & (lE['ent_t'] <= d) & (lE['why'].isin(['rule', 'ma_daily']))].itertuples():
                    g = -r.proceeds * (wret(r.j, d + 1, k0 + 1) - w50(d + 1, k0 + 1))
                    Cv.append(dict(month=p['month'], code=str(P.COLS[r.j]), contrib=g / base, still_top20=r.j in p['off_top20'],
                                   rebought=bool(((lE['j'] == r.j) & (lE['ent_t'] == k0 + 1)).any())))
        A, A2, Bv, Cv = pd.DataFrame(A), pd.DataFrame(A2), pd.DataFrame(Bv), pd.DataFrame(Cv)
        # 逐月實際差：log(E/B) 從本月試算日到下月試算日的變化
        ds = [p['d'] for p in plan] + [P.T - 1]
        lr = np.log(navE / navB)
        mon = []
        for i, p in enumerate(plan):
            a, b = ds[i] - off, ds[i + 1] - off
            mon.append(dict(month=p['month'], signal_date=str(P.IDX[p['k0']].date()), d_logratio=float(lr[b] - lr[a])))
        mon = pd.DataFrame(mon)
        ys = {}
        for y in range(2015, 2027):
            a_, b_ = f'{y}-01-01', f'{y}-12-31'
            sE_, sB_ = nE.loc[a_:b_], nB.loc[a_:b_]
            if len(sE_) < 2:
                continue
            pa = nE.loc[:a_].iloc[-1] if y > 2015 else sE_.iloc[0]; pb = nB.loc[:a_].iloc[-1] if y > 2015 else sB_.iloc[0]
            ys[y] = dict(E=float(sE_.iloc[-1] / pa - 1), CUR=float(sB_.iloc[-1] / pb - 1))
            ys[y]['diff'] = ys[y]['E'] - ys[y]['CUR']
        roll = (pd.Series(lr, index=nE.index).diff(252)).dropna()
        def sm(df, col='contrib'):
            return dict(n=int(len(df)), sum_logpct=float(df[col].sum() * 100) if len(df) else 0.0, per_year_pct=float(df[col].sum() * 100 / ((DE - D0).days / 365.25)) if len(df) else 0.0,
                        mean_bp=float(df[col].mean() * 1e4) if len(df) else 0.0, pct_positive=float((df[col] > 0).mean()) if len(df) else np.nan)
        decomp[nm] = dict(
            a1_official_bought_early=sm(A), a1_avg_stock_minus_e50_pct=float((A['stock_win'] - A['e50_win']).mean() * 100) if len(A) else None,
            a2_top20_kept_extra_holding=sm(A2), a2_avg_hold_days=float(A2['hold_days'].mean()) if len(A2) else None,
            noslot_E=int(sE['noslot']), noslot_CUR=int(sB['noslot']), n_buy_E=int(sE['n_buy']), n_buy_CUR=int(sB['n_buy']),
            b_dropped=sm(Bv), b_gross=sm(Bv, 'gross'), b_costdrag=sm(Bv, 'costdrag'), b_n_later_in_official_buy=int(Bv['in_off_tgt'].sum()) if len(Bv) else 0,
            c_early_sold=sm(Cv) if len(Cv) else None, c_n_still_top20=int(Cv['still_top20'].sum()) if len(Cv) else 0, c_n_rebought=int(Cv['rebought'].sum()) if len(Cv) else 0,
            sum_components_logpct=float((A['contrib'].sum() if len(A) else 0) + (A2['contrib'].sum() if len(A2) else 0) + (Bv['contrib'].sum() if len(Bv) else 0) + (Cv['contrib'].sum() if len(Cv) else 0)) * 100,
            actual_final_logratio_pct=float(lr[-1] * 100),
            monthly=dict(mean_pct=float(mon['d_logratio'].mean() * 100), median_pct=float(mon['d_logratio'].median() * 100), pct_months_better=float((mon['d_logratio'] > 0).mean()),
                         worst_pct=float(mon['d_logratio'].min() * 100), worst_month=str(mon.loc[mon['d_logratio'].idxmin(), 'signal_date']),
                         best_pct=float(mon['d_logratio'].max() * 100), best_month=str(mon.loc[mon['d_logratio'].idxmax(), 'signal_date']),
                         p05_pct=float(mon['d_logratio'].quantile(0.05) * 100), p95_pct=float(mon['d_logratio'].quantile(0.95) * 100),
                         worst5=[(r.signal_date, round(r.d_logratio * 100, 2)) for r in mon.nsmallest(5, 'd_logratio').itertuples()],
                         best5=[(r.signal_date, round(r.d_logratio * 100, 2)) for r in mon.nlargest(5, 'd_logratio').itertuples()]),
            rolling_252d_logratio=dict(worst_pct=float(roll.min() * 100), worst_end=str(roll.idxmin().date()), best_pct=float(roll.max() * 100), pct_windows_better=float((roll > 0).mean())),
            yearly=ys)
        if nm == 'E5' or nm == 'E10':
            A.to_csv(HERE / f'decomp_{nm}_a1.csv', index=False); A2.to_csv(HERE / f'decomp_{nm}_a2.csv', index=False); Bv.to_csv(HERE / f'decomp_{nm}_b.csv', index=False)
            if len(Cv):
                Cv.to_csv(HERE / f'decomp_{nm}_c.csv', index=False)
            mon.to_csv(HERE / f'monthly_{nm}.csv', index=False)
res['decomposition_100w_shift0'] = decomp
res['meta'].update(runtime_s=round(time.time() - t00, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024), skipped_months=skipped_all)
(HERE / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps(dict(overlap={k: v['all'] for k, v in ov.items()}, fate=ov_t20, summary=summ), ensure_ascii=False, indent=0, default=str)[:6000])
