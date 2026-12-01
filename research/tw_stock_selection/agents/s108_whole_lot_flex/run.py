#!/usr/bin/env python3
"""S108 主程式：python3 -I -B run.py → results.json、navs.csv.gz。單行程。先重跑第 0 步的核心驗收（位移 0），對不上就停。
情境（s108lib.SCEN）：Z0h（現行原樣、2020-10-26 前只整張，參考）、Z0（可買零股）、W1（只整張買不起放棄）、W2（四捨五入至少 1 張）、
W3／W4（每檔固定 1／2 張、0050 底倉 30%、外部注資不提領、時間加權報酬）、W3p／W4p（同上但每換股日把帳戶調成 70% 個股＋30% 0050，多的提領）。
起跑：2018-12-28 全現金（主）；2015-07-01（參考）。20 條路徑＝位移 0～3 × 本金 ×{0.8,…,1.2}；W3／W4 系列從 0 元起、與本金無關，只有 4 條（位移）。
另跑門檻掃描：Z0、W1、W2 × 本金 50 萬～2,000 萬（2019 起、20 條）。"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s108lib as L
from s108lib import stlib, s10lib

t_all = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
print('載入', round(time.time() - t_all), 's', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE, D19 = P.IDX[P.t0], P.IDX[-1], lastb('2019-01-01')
T19 = int(np.searchsorted(P.IDX.values, np.datetime64(D19)))
assert str(D19.date()) == '2018-12-28'
O, C, R, REF, E50, E50O = P.O, P.CF, P.R, P.REF, P.E50, P.E50O
bench = pd.Series(E50, index=P.IDX)
BEN = {'2019': dict(cagr=stlib.cagr(bench, D19, DE), maxdd=stlib.maxdd(bench, D19, DE)), 'full': dict(cagr=stlib.cagr(bench, D0, DE), maxdd=stlib.maxdd(bench, D0, DE))}
WIN = {'2019': (T19, D19), 'full': (None, D0)}
ck = lambda c: f'{int(round(c / 1e4))}萬'
SCN_CAP = ('Z0h', 'Z0', 'W1', 'W2')
SCN_INJ = ('W3', 'W4', 'W3p', 'W4p', 'W3E', 'W3pE')
SWEEP_INJ = 20000.0
SCAN_CAPS = (5e5, 7e5, 1e6, 1.5e6, 2e6, 3e6, 4e6, 5e6, 7e6, 1e7, 1.5e7, 2e7)


def expost(S, t, j):
    """放棄的那一筆若照買（開盤買、出場規則標記後次日開盤賣、未扣成本）的事後報酬，與同期 0050（開盤到開盤）。"""
    X, mh = S['X'], S['max_hold']
    if not (np.isfinite(O[t, j]) and O[t, j] > 0):
        return None
    v = C[t, j] / O[t, j]; tt = t
    while True:
        if X[tt, j] or (mh is not None and tt - t >= mh - 1) or tt >= P.T - 1:
            break
        if P.MK[tt + 1, j] == 0 and not P.MK[tt + 1:, j].any():
            break
        tt += 1; v *= (1 + R[tt, j]) if np.isfinite(R[tt, j]) else 1.0
    if tt >= P.T - 1:
        return dict(ret=float(v - 1), b=float(E50[P.T - 1] / E50O[t] - 1), days=int(tt - t))
    o2 = O[tt + 1, j]
    r2 = v * (o2 / REF[tt + 1, j]) if np.isfinite(o2) and o2 > 0 and np.isfinite(REF[tt + 1, j]) and REF[tt + 1, j] > 0 else v
    return dict(ret=float(r2 - 1), b=float(E50O[tt + 1] / E50O[t] - 1), days=int(tt + 1 - t))


def metrics(nav, lg, st, win, S, detail=False):
    tw = st['twr']; d0 = WIN[win][1]
    m = dict(cagr=stlib.cagr(tw, d0, DE), maxdd=stlib.maxdd(tw, d0, DE), avg_npos=float(st['avg_npos']),
             n_buy=int(st['n_buy']), n_closed=int((lg['why'] != 'open_end').sum()),
             avg_stockfrac=float(np.nanmean(st['stockfrac'].to_numpy())))
    w = st['wmax'].dropna()
    m['wmax_median'] = float(w.median()) if len(w) else float('nan'); m['wmax_max'] = float(w.max()) if len(w) else float('nan')
    m['n_aband'] = len(st['aband'])
    m['aband_by'] = {k: sum(1 for a in st['aband'] if a[2] == k) for k in ('blk_lot', 'blk_min', 'blk_nocash', 'blk_cap')}
    lx = st['lotx']
    if lx['ratio']:
        q = np.array(lx['ratio'], dtype=float)
        m['lot'] = dict(reduced=lx['reduced'], up=lx['up'], down=lx['down'], same=lx['same'], ratio_median=float(np.nanmedian(q)),
                        ratio_p10=float(np.nanpercentile(q, 10)), ratio_p90=float(np.nanpercentile(q, 90)), ratio_max=float(np.nanmax(q)))
    fl = st['flows']
    if (fl != 0).any():
        inj = fl[fl > 0]; wd = fl[fl < 0]; cum = fl.cumsum()
        m['inject'] = dict(total_in=float(inj.sum()), n_in_days=int(len(inj)), max_in_day=float(inj.max()) if len(inj) else 0.0, mean_in_day=float(inj.mean()) if len(inj) else 0.0,
                           total_out=float(-wd.sum()), n_out_days=int(len(wd)), net_max=float(cum.max()), net_mean=float(cum.mean()), net_end=float(cum.iloc[-1]),
                           nav_end=float(nav.iloc[-1]), nav_max=float(nav.max()), nav_mean=float(nav.mean()),
                           first_year_in=float(inj[inj.index <= inj.index[0] + pd.Timedelta(days=365)].sum()) if len(inj) else 0.0,
                           yearly_in={int(k): float(v) for k, v in inj.groupby(inj.index.year).sum().items()})
        if lg is not None and len(lg):
            m['inject']['buy_lot_value_median'] = float(np.median(lg['cost'])); m['inject']['buy_lot_value_max'] = float(lg['cost'].max()); m['inject']['buy_lot_value_min'] = float(lg['cost'].min())
    if detail and st['aband']:
        ex = [expost(S, t, j) for t, j, _ in st['aband']]
        ex = [e for e in ex if e is not None]
        if ex:
            r = np.array([e['ret'] for e in ex]); b = np.array([e['b'] for e in ex])
            m['aband_expost'] = dict(n=len(ex), ret_mean=float(r.mean()), ret_median=float(np.median(r)), win_frac=float((r > 0).mean()),
                                     b_mean=float(b.mean()), excess_mean=float((r - b).mean()), beat_0050_frac=float((r > b).mean()))
        # 已成交（同一條路徑）的平均報酬供對照
        if len(lg):
            m['traded_ret_mean'] = float(lg['ret'].mean())
    return m


res = dict(src_sha=L.SRC_SHA, window=dict(start2019=str(D19.date()), start_full=str(D0.date()), end=str(DE.date())), bench_0050=BEN,
           cells={}, scan={}, acceptance={})
navs = {'0050_2019': bench.loc[D19:] / bench.loc[D19]}
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    if s == 0:
        nav, lg, st = L.sim_official(P, S, U)
        n3, l3, _ = L.simulate_s108(P, S, U, capital=1e6, start_t=None, odd_from='hist', track=True, **L.KW)
        ref = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)['E0|W10_70']
        cols = ['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares']
        acc = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), n_closed=int((lg['why'] != 'open_end').sum()),
                   nav_diff=float((nav.round(2) - ref).abs().max()), copy_identical=bool(np.array_equal(nav.to_numpy(), n3.to_numpy()) and lg[cols].equals(l3[cols])))
        acc['ok'] = bool(abs(acc['since2019'] - L.TARGET['since2019']) < 1e-9 and abs(acc['full'] - L.TARGET['full']) < 1e-9 and acc['n_closed'] == 381
                         and acc['nav_diff'] == 0 and acc['copy_identical'])
        res['acceptance'] = acc
        assert acc['ok'], f'驗收失敗 {acc}'
        del nav, lg, st, n3, l3
    for win, (st_t, _) in WIN.items():
        for sc in SCN_CAP:
            for c in L.CAPS:
                for mlt in L.MULTS:
                    main = (s == 0 and mlt == 1.0)
                    nav, lg, st = L.sim(P, S, U, c * mlt, sc, st_t)
                    m = metrics(nav, lg, st, win, S, detail=main)
                    cell = res['cells'].setdefault(f'{win}|{sc}|{ck(c)}', dict(paths={}))
                    cell['paths'][f'x{mlt}|+{s}'] = m
                    if main:
                        cell['main'] = m
                        if win == '2019':
                            navs[f'{sc}|{ck(c)}'] = st['twr'].loc[D19:]
        for sc in SCN_INJ:
            nav, lg, st = L.sim(P, S, U, 0.0, sc, st_t, sweep=SWEEP_INJ)
            m = metrics(nav, lg, st, win, S, detail=(s == 0))
            cell = res['cells'].setdefault(f'{win}|{sc}|注資', dict(paths={}))
            cell['paths'][f'+{s}'] = m
            if s == 0:
                cell['main'] = m
                if win == '2019':
                    navs[f'{sc}|注資'] = st['twr'].loc[D19:]
                    # W3 主路徑：每日帳戶淨值、累計投入
                    navs[f'{sc}|帳戶淨值'] = nav.loc[D19:]; navs[f'{sc}|累計淨投入'] = st['flows'].cumsum().loc[D19:]
    for sc in ('Z0', 'W1', 'W2'):
        for c in SCAN_CAPS:
            for mlt in L.MULTS:
                nav, lg, st = L.sim(P, S, U, c * mlt, sc, T19)
                tw = st['twr']
                res['scan'].setdefault(f'{sc}|{ck(c)}', {})[f'x{mlt}|+{s}'] = dict(cagr=stlib.cagr(tw, D19, DE), maxdd=stlib.maxdd(tw, D19, DE),
                                                                                  n_aband=len(st['aband']), avg_npos=float(st['avg_npos']),
                                                                                  wmax_median=float(st['wmax'].dropna().median()))
    del S; gc.collect()
    print('位移', s, round(time.time() - t_all), 's', rss(), 'MB', flush=True)

# ---- 彙總
for key, cell in res['cells'].items():
    win = key.split('|')[0]; B = BEN[win]['cagr']
    pp = list(cell['paths'].values())
    g = lambda k: np.array([v[k] for v in pp], dtype=float)
    cell['summary'] = dict(n=len(pp), cagr_median=float(np.median(g('cagr'))), cagr_min=float(g('cagr').min()), cagr_max=float(g('cagr').max()),
                           excess_median=float(np.median(g('cagr')) - B), above_0050=int((g('cagr') > B).sum()),
                           maxdd_median=float(np.median(g('maxdd'))), maxdd_worst=float(g('maxdd').min()), avg_npos_median=float(np.median(g('avg_npos'))),
                           wmax_median_median=float(np.nanmedian(g('wmax_median'))), wmax_max_max=float(np.nanmax(g('wmax_max'))),
                           n_aband_median=float(np.median(g('n_aband'))), avg_stockfrac_median=float(np.median(g('avg_stockfrac'))))
for key, cell in res['cells'].items():
    win, sc, cap = key.split('|')
    zk = f'{win}|Z0|{cap if cap != "注資" else "100萬"}'
    cell['summary']['diff_vs_Z0'] = cell['summary']['cagr_median'] - res['cells'][zk]['summary']['cagr_median']
    cell['summary']['diff_vs_Z0_ref'] = zk
for key, d in res['scan'].items():
    v = list(d.values()); g = lambda k: np.array([x[k] for x in v], dtype=float)
    res['scan'][key] = dict(cagr_median=float(np.median(g('cagr'))), above_0050=int((g('cagr') > BEN['2019']['cagr']).sum()), maxdd_median=float(np.median(g('maxdd'))),
                            n_aband_median=float(np.median(g('n_aband'))), avg_npos_median=float(np.median(g('avg_npos'))), wmax_median_median=float(np.median(g('wmax_median'))),
                            paths=d)
thr = {}
for sc in ('W1', 'W2'):
    rows = []
    for c in SCAN_CAPS:
        z = res['scan'][f'Z0|{ck(c)}']['cagr_median']; w = res['scan'][f'{sc}|{ck(c)}']['cagr_median']
        rows.append(dict(cap=ck(c), Z0=z, W=w, gap=w - z))
    ok = [r['cap'] for r in rows if r['gap'] >= -0.01]
    thr[sc] = dict(rows=rows, first_within_1pp=ok[0] if ok else None,
                   stays_within_from=next((rows[i]['cap'] for i in range(len(rows)) if all(r['gap'] >= -0.01 for r in rows[i:])), None))
res['threshold_1pp'] = thr
res['peak_mb'] = rss(); res['secs'] = round(time.time() - t_all)
for cell in res['cells'].values():                          # 路徑明細只留主要欄位，控制檔案大小
    for k, v in cell['paths'].items():
        cell['paths'][k] = {a: v[a] for a in ('cagr', 'maxdd', 'avg_npos', 'n_aband', 'wmax_median', 'wmax_max', 'avg_stockfrac') if a in v} | ({'inject': {b: v['inject'][b] for b in ('total_in', 'net_max', 'net_mean', 'nav_end')}} if 'inject' in v else {})
for k in res['scan']:
    res['scan'][k]['paths'] = {a: round(b['cagr'], 6) for a, b in res['scan'][k]['paths'].items()}
json.dump(res, open(HERE / 'results.json', 'w'), ensure_ascii=False, indent=1)
pd.DataFrame(navs).round(6).to_csv(HERE / 'navs.csv.gz')
print('0050', BEN)
for key, cell in res['cells'].items():
    sm = cell['summary']; mn = cell['main']
    print(f"{key:<18} 中位 {sm['cagr_median']*100:6.2f}% 超額 {sm['excess_median']*100:6.2f} 勝 {sm['above_0050']:2d}/{sm['n']} 回撤 {sm['maxdd_median']*100:6.2f} "
          f"持股 {sm['avg_npos_median']:.2f} 單檔最大 {sm['wmax_median_median']*100:.1f}%/{sm['wmax_max_max']*100:.1f}% 差Z0 {sm['diff_vs_Z0']*100:+.2f} 放棄 {sm['n_aband_median']:.0f} "
          f"股比 {sm['avg_stockfrac_median']*100:.1f}%", mn.get('aband_expost', ''), mn.get('inject', {}).get('total_in', ''))
print(json.dumps(thr, ensure_ascii=False))
print('done', res['secs'], 's', res['peak_mb'], 'MB')
