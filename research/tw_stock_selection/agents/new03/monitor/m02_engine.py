#!/usr/bin/env python3
"""MON-38 m02：自寫引擎重算 NDX_K5（選中，嚴／×2）、SOX_K10（另一主格）、D2_beta0（純反轉對照）、D1_all，並和 nav_main.csv.gz／results.json 比對。
不 import uslib／run.py／cslib／longlib。python3 -I -B m02_engine.py"""
import json, time, resource, pickle
from pathlib import Path
import sys
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mlib38 as M

H = Path(__file__).resolve().parent; NEW = H.parent
t0 = time.time()
P = M.load_price(); E50 = M.load_0050(P); U, _ = M.universe(P)
IDX = P['IDX']; T, N = P['C'].shape
tS = int(np.where(IDX == M.T_START)[0][0])
print('載入', round(time.time() - t0, 1), 's', T, N, '股池平均（tS 起）', U[tS:].sum(1).mean())
res = json.loads((NEW / 'results.json').read_text())
out = dict(T=T, N=N, universe_mean=float(U[tS:].sum(1).mean()), universe_mean_research=res['data_check']['universe_mean_after_start'])
# ---- 美股：自建對齊 vs 對齊表
al = pd.read_csv(M.RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', dtype=str).set_index('tw_date')
al.index = pd.to_datetime(al.index); al = al.reindex(IDX)
US = {}
for ser in ('SOX', 'NDX'):
    px = M.us_closes(ser)
    u, d1, d0, nn = M.us_ret_mine(IDX, px)
    same1 = (d1 == pd.to_datetime(al['us_close_date'])).mean()
    n_tab = al['n_new_us_sessions'].astype(float).astype(int).values
    # 對齊表口徑的 u（照 PREREG 文字：收盤(us_close_date)/收盤(us_prev_close_date_for_return)−1，n=0→0）
    c1 = px.reindex(pd.to_datetime(al['us_close_date'])).values; c0 = px.reindex(pd.to_datetime(al['us_prev_close_date_for_return'])).values
    ut = np.where(n_tab > 0, c1 / c0 - 1, 0.0)
    out[f'us_{ser}'] = dict(close_date_match=float(same1), n_match=float((nn == n_tab)[1:].mean()), max_abs_u_diff=float(np.nanmax(np.abs(ut - u)[1:])),
                            n_close_date_ge_tw=int((d1.values >= IDX.values).sum()), n_zero=int((n_tab == 0).sum()), n_multi=int((n_tab >= 2).sum()),
                            n_missing_c1=int(np.isnan(c1[n_tab > 0]).sum()))
    US[ser] = ut
    print(ser, out[f'us_{ser}'])
# ---- 牽動統計
LK = {}
for ser in ('SOX', 'NDX'):
    b, c, n = M.link(P, US[ser]); cp, nsmall = M.pctrank(c, U)
    LK[ser] = (b, cp, c, n)
    out[f'link_{ser}'] = dict(rank_rows_lt20_after_start=int(sum(1 for t in range(tS, T) if (U[t] & np.isfinite(c[t])).sum() < 20)))
    print('牽動', ser, round(time.time() - t0, 1), 's', out[f'link_{ser}'])
tV = int(np.searchsorted(IDX.values, np.datetime64('2019-05-01')))
nav0 = pd.read_csv(NEW / 'nav_main.csv.gz', index_col=0, parse_dates=True)
trd = pd.read_csv(NEW / 'trades_main.csv.gz', parse_dates=['ent_date', 'exit_date', 'sig_date'])
SIG = {}
cells = {'NDX_K5': ('NDX', 5, True, False), 'SOX_K10': ('SOX', 10, True, False), 'D2_beta0': ('NDX', 5, True, True), 'D1_all': ('NDX', 5, False, False)}
cmp = {}
for name, (ser, K, up, b0) in cells.items():
    b, cp, c, n = LK[ser]
    S, KK, UK, RK, gap, L = M.signals(P, U, b, cp, US[ser], K, need_up=up, beta0=b0)
    SIG[name] = (S, KK)
    info = dict(days_with_signal=int(S.any(1).sum()), signals_train=int(S[tS:tV].sum()), signals_valid=int(S[tV:].sum()), mean_linked=float(L.sum(1).mean()))
    if name in res['data_check']['signal_info']:
        ri = res['data_check']['signal_info'][name]
        info['research'] = dict(days_with_signal=ri['days_with_signal'], signals_train=res['data_check']['signals_train'][name],
                                signals_valid=res['data_check']['signals_valid'][name], mean_linked=ri['mean_linked'])
    elif name == 'D2_beta0':
        info['research'] = res['desc_info']['D2']
    else:
        info['research'] = res['desc_info']['D1']
    for cm, lab in ((1.0, ''), (2.0, '_x2')) if name == 'NDX_K5' else ((1.0, ''),):
        nav, tr, cnt = M.run(P, E50, S, KK, cm=cm)
        key = name + lab
        ref = nav0[key].dropna()
        d = (nav.reindex(ref.index) / ref - 1).abs()
        st = {w: M.stats(nav, *getattr(M, w)) for w in ('TRAIN', 'VALID', 'FULL')}
        rk = res['cells'].get(name) if lab == '' else res['cells_x2'].get(name)
        if rk is None:
            rk = res[key]
        rt = trd[trd['cell'] == name] if lab == '' else None
        row = dict(max_rel_nav_diff=float(d.max()), n_trades=len(tr), n_trades_research=(len(rt) if rt is not None else None), engine=cnt,
                   mine={w: st[w] for w in st},
                   research={w: dict(CAGR=rk[w.lower()]['CAGR'], MDD=rk[w.lower()]['maxDD'], sharpe=rk[w.lower()]['sharpe'], dsr=rk[w.lower()]['dsr'])
                             for w in ('TRAIN', 'VALID', 'FULL')})
        row['max_pp_diff'] = max(max(abs(row['mine'][w]['CAGR'] - row['research'][w]['CAGR']), abs(row['mine'][w]['MDD'] - row['research'][w]['MDD'])) * 100 for w in st)
        if rt is not None:
            a = tr.sort_values(['et', 'j']).reset_index(drop=True); bb = rt.sort_values(['ent_t', 'code']).reset_index(drop=True)
            a = a.sort_values(['et', 'code']).reset_index(drop=True)
            if len(a) == len(bb):
                row['trade_exact'] = dict(code=int((a['code'].values != bb['code'].astype(str).values).sum()), exit=int((a['xt'].values != bb['exit_t'].values).sum()),
                                          pnl_maxdiff=float(np.abs(a['pnl'].values - bb['pnl'].values).max()))
        cmp[key] = row
        print(key, '淨值最大相對差', row['max_rel_nav_diff'], '最大 pp 差', row['max_pp_diff'], '交易', len(tr), row['n_trades_research'], row.get('trade_exact'), round(time.time() - t0, 1), 's')
        for w in st:
            print('   ', w, {k: round(v * 100, 3) if k in ('CAGR', 'MDD') else round(v, 4) for k, v in row['mine'][w].items()})
        if lab == '':
            nav.to_frame(key).to_csv(H / f'm02_nav_{key}.csv.gz'); tr.to_csv(H / f'm02_trades_{key}.csv.gz', index=False)
    print('  訊號', name, info)
    cmp[name + '_sig'] = info
out['cmp'] = cmp
out['runtime_s'] = round(time.time() - t0, 1); out['maxrss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
(H / 'm02_summary.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
# 存訊號與中間量供 m03／m04 使用（只在 monitor/）
np.savez_compressed(H / 'm02_cache.npz', S_NDX5=SIG['NDX_K5'][0], K_NDX5=SIG['NDX_K5'][1], S_D2=SIG['D2_beta0'][0], K_D2=SIG['D2_beta0'][1],
                    b_NDX=LK['NDX'][0], cp_NDX=LK['NDX'][1], c_NDX=LK['NDX'][2], n_NDX=LK['NDX'][3], U=U, u_NDX=US['NDX'], u_SOX=US['SOX'])
print('完成', out['runtime_s'], 's RSS', out['maxrss_mb'])
