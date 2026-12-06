#!/usr/bin/env python3
"""MON-39 任務一：獨立重算 NEW-04 選中格 FIRST_H20（嚴成本、成本×2）、ALL_H20、ALL_H120、FIRST_H120（嚴成本；120 日格跨減資停止買賣期）的逐日淨值與交易。
不 import NEW-04 的 evlib／run（只照 PREREG 文字自寫）；共用面板修正函式取自 cslib（研究中心共用庫，受檢對象之一，任務二另有獨立遮罩比對）。
python3 -I -B mon39_recompute.py → recompute_summary.txt、recompute_trades_FIRST_H20.csv、recompute_nav.csv、event_sample.csv"""
import sys, glob, json, math
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); AG = RS / 'agents'; RAW = RS / 'raw'
OUT = Path(__file__).resolve().parent
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import cslib  # noqa: E402

END = pd.Timestamp('2026-10-22'); T_START = pd.Timestamp('2007-12-31'); ODD = pd.Timestamp('2020-10-26'); LIMCUT = pd.Timestamp('2015-06-01')
SPLIT = pd.Timestamp('2015-08-24')
FEE, TAX, MINFEE, TAXETF, XS = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
CAP = 1e7; SLOTS = 10; CAPPCT = 0.05
CASH = '現金減資|退還股款|現金退還|返還股款|退還股東|現金返還|發還股款|退回股款'
EXCL = ('彌補虧損|子公司|代.{0,12}公告|基準日|換股|換發|變更登記|債權人|調整|不繼續|撤銷|撤回|取消|終止|停止辦理|暫緩|延後|'
        '更正|補充|股東會|股東常會|股東臨時會|恢復買賣|停止買賣|庫藏|限制員工|註銷|投資公司|轉投資|被投資|孫公司|分公司|核准|生效|發放|計畫書|計劃書')


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def lim(ref, pct):
    u = ref * (1 + pct); tu = tick(u); u = np.floor(u / tu + 1e-9) * tu
    d = ref * (1 - pct); td = tick(d); d = np.ceil(d / td - 1e-9) * td
    return u, d


def events():
    L = []
    for f in sorted(glob.glob(str(RAW / 'ext_events/news_subjects/news_*.csv.gz'))):
        d = pd.read_csv(f, dtype=str, usecols=['stock_id', 'date', 'time', 'subject'])
        L.append(d[d['subject'].str.contains('減資', na=False)])
    d = pd.concat(L, ignore_index=True)
    d = d[d['stock_id'].str.fullmatch(r'\d{4}', na=False)].copy()
    s = d['subject'].str.replace(r'\s', '', regex=True)
    d = d[s.str.contains(CASH) & s.str.contains('董事會') & s.str.contains('決議|通過|擬') & ~s.str.contains(EXCL)].copy()
    d['date'] = pd.to_datetime(d['date']); d['time'] = d['time'].fillna('')
    d = d.sort_values(['stock_id', 'date', 'time'], kind='mergesort')
    out, last = [], {}
    for c, dt, tm, sb in zip(d['stock_id'], d['date'], d['time'], d['subject']):
        p = last.get(c)
        if p is None or (dt - p).days > 180:
            out.append((c, dt, tm, sb, p is None or (dt - p).days > 1095)); last[c] = dt
    return pd.DataFrame(out, columns=['code', 'date', 'time', 'subject', 'first'])


def main():
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); k = idx <= END
    IDX = idx[k]; COLS = np.array(z['COLS']).astype(str); T, N = int(k.sum()), len(COLS)
    O, C, AMT, CHG, MK = z['O'][k], z['C'][k], z['AMT'][k], z['CHG'][k], z['MK'][k]
    ci = {c: j for j, c in enumerate(COLS)}; di = {d: i for i, d in enumerate(IDX)}
    has = np.isfinite(C) & (C > 0)
    CHG, _ = cslib.exright_fix_chg(IDX, COLS, C, CHG, MK, cslib.load_twt49u())
    CHG, _ = cslib.reduce_fix_chg(IDX, COLS, C, CHG, MK, cslib.load_reduce())
    EV = events()
    # 2015-08-24 前減資參考價重建（自寫）
    fs = sorted(glob.glob(str(RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')))
    sh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in fs])
    sh = sh[(sh['market'] == 'twse') & (sh['issued_shares'] > 0)]; sh['date'] = pd.to_datetime(sh['date'])
    shg = {c: g.sort_values('date') for c, g in sh.groupby('stock_id')}
    reb = []
    for c, d in zip(EV['code'], EV['date']):
        if c not in ci:
            continue
        j = ci[c]; h = has[:, j]
        t = max(int(np.searchsorted(IDX.values, np.datetime64(d), 'right')), 1)
        t2 = int(np.searchsorted(IDX.values, np.datetime64(d + pd.Timedelta(days=500)), 'right'))
        while t < min(t2, T):
            if not h[t] and h[t - 1]:
                u = t
                while u < T and not h[u]:
                    u += 1
                if u < T and u - t >= 2:
                    reb.append((c, j, t, u)); break
                t = u
            t += 1
    rebt = []
    for c, j, gs, ge in set(reb):
        if IDX[ge] >= SPLIT:
            continue
        if c == '3040' and IDX[ge] == pd.Timestamp('2015-01-23'):
            ref, r, ok = 41.28, np.nan, True
        else:
            g = shg.get(c); b = g[g['date'] < IDX[gs]] if g is not None else []; a = g[g['date'] >= IDX[ge]] if g is not None else []
            if not len(b) or not len(a):
                ref, r, ok = np.nan, np.nan, False
            else:
                r = 1 - a['issued_shares'].iloc[0] / b['issued_shares'].iloc[-1]
                ref = (C[gs - 1, j] - 10 * r) / (1 - r) if r < 1 else np.nan
                lm = 0.07 if IDX[ge] < LIMCUT else 0.10
                ok = bool(r >= 0.01 and np.isfinite(ref) and ref > 0 and abs(C[ge, j] / ref - 1) <= lm + 0.005)
        CHG[ge, j] = C[ge, j] - ref if ok else 0.0
        rebt.append((c, str(IDX[ge].date()), ref, r, ok))
    ref = C - CHG; ref[~(ref > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = C / ref - 1
    R[np.abs(R) > 0.5] = np.nan
    CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(np.isfinite(R), R, np.where(has, C / prevC - 1, 0.0))
    R = np.where(np.isfinite(R), R, 0.0)
    REF = np.where(np.isfinite(ref), ref, prevC)
    cut = int(np.searchsorted(IDX.values, np.datetime64(LIMCUT), 'left'))
    LU = np.full((T, N), np.nan); LD = LU.copy()
    LU[:cut], LD[:cut] = lim(REF[:cut], 0.07); LU[cut:], LD[cut:] = lim(REF[cut:], 0.10)
    AMT0 = np.where(has & np.isfinite(AMT), AMT, 0.0)
    amt60 = pd.DataFrame(AMT0).rolling(60, min_periods=60).mean().to_numpy()
    nbar = np.cumsum(MK > 0, axis=0)
    INN = np.load(CACHE / 'innov.npz')['A'][:T].astype(bool)
    codes = pd.Series(COLS); common = (codes.str.fullmatch(r'[1-9]\d{3}') & ~codes.str.startswith('91')).to_numpy()
    # 處置、全額交割
    dp = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
    dp = dp[(dp['market'] == 'twse') & dp['stock_id'].isin(ci)].dropna(subset=['announce_date', 'start_date', 'end_date'])
    DX = np.zeros((T, N), bool); iv = IDX.values
    for c, a_, s_, e_ in zip(dp['stock_id'], dp['announce_date'], dp['start_date'], dp['end_date']):
        ia = np.searchsorted(iv, np.datetime64(pd.Timestamp(a_)), 'left'); i1 = np.searchsorted(iv, np.datetime64(pd.Timestamp(e_)), 'right')
        DX[ia:i1, ci[c]] = True
    fl = []
    for f in glob.glob(str(RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet')):
        fl.append(pd.read_parquet(f, columns=['date', 'code']))
    fd = pd.concat(fl); fd['date'] = pd.to_datetime(fd['date']); fd['code'] = fd['code'].astype(str)
    fd = fd[fd['code'].isin(ci) & fd['date'].isin(di)]
    FD = np.zeros((T, N), bool); FD[fd['date'].map(di).to_numpy(), fd['code'].map(ci).to_numpy()] = True
    FDX = FD.copy(); FDX[:-1] |= FD[1:]
    with np.errstate(invalid='ignore'):
        U = (MK == 1) & common[None, :] & ~INN & has & (amt60 >= 5e6) & (nbar >= 60) & ~DX & ~FDX
    # 0050
    s = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj'].sort_index()
    E50C = s.reindex(IDX.union(s.index)).ffill().reindex(IDX).to_numpy()
    eo = pd.read_csv(CACHE / 'e50_ohlc.csv', parse_dates=['date']).set_index('date').reindex(IDX)
    E50O = np.where(np.isfinite(eo['open'] / eo['close']), E50C * (eo['open'] / eo['close']).to_numpy(), np.r_[np.nan, E50C[:-1]])
    E50raw = eo['open'].to_numpy()

    def signals(first_only):
        sig = np.zeros((T, N), bool); rk = np.full((T, N), np.nan); det = []
        for c, d, f in zip(EV['code'], EV['date'], EV['first']):
            if (first_only and not f) or c not in ci:
                continue
            e = int(np.searchsorted(iv, np.datetime64(d), 'right'))
            if e >= T or e < 1:
                continue
            j = ci[c]
            det.append((c, d, IDX[e], bool(U[e - 1, j])))
            if U[e - 1, j]:
                sig[e - 1, j] = True; rk[e - 1, j] = amt60[e - 1, j]
        return sig, rk, pd.DataFrame(det, columns=['code', 'pub_date', 'entry_date', 'in_u'])

    def sim(sig, rk, H, cm):
        fee, tax, mf, xs = FEE * cm, TAX * cm, MINFEE * cm, XS * cm
        t0 = int(np.searchsorted(iv, np.datetime64(T_START), 'left')); odd = int(np.searchsorted(iv, np.datetime64(ODD), 'left'))
        cash = 0.0; v50 = CAP; pos = {}; nav = np.full(T, np.nan); nav[t0] = CAP; log = []
        for t in range(t0 + 1, T):
            po = E50raw[t] if np.isfinite(E50raw[t]) and E50raw[t] > 0 else 100.0
            s50 = 0.5 * cm * (0.01 if po < 50 else 0.05) / po
            v50 *= E50O[t] / E50C[t - 1]
            sold = set()
            for j in list(pos):
                p = pos[j]
                if MK[t, j] == 0 and not MK[t:, j].any():
                    cash += p['v']; log.append((COLS[j], p['e'], t, p['cost'], p['proc'] + p['v'], 'delist')); del pos[j]; sold.add(j); continue
                if not p['flag']:
                    continue
                o = O[t, j]
                if not (np.isfinite(o) and o > 0) or o <= LD[t, j] + 1e-9:
                    continue
                vo = p['v'] * o / REF[t, j]; fr = 1.0
                if np.isfinite(AMT[t, j]) and vo > CAPPCT * AMT[t, j]:
                    fr = CAPPCT * AMT[t, j] / vo
                sl = 0.5 * cm * float(tick(o)) / o + xs
                g = vo * fr * (1 - sl); f = max(mf, g * fee) if fee > 0 else 0.0; tx = g * tax
                net = max(g - f - tx, 0.0); cash += net; sold.add(j)
                if fr >= 1.0:
                    log.append((COLS[j], p['e'], t, p['cost'], p['proc'] + net, 'time')); del pos[j]
                else:
                    p['proc'] += net; p['v'] *= 1 - fr
            cand = [j for j in np.flatnonzero(sig[t - 1]) if j not in pos and j not in sold]
            if cand:
                free = SLOTS - len(pos)
                order = sorted(cand, key=lambda j: (-np.nan_to_num(rk[t - 1, j], nan=-1e18), j))
                eq = cash + v50 + sum(p['v'] * (O[t, q] / REF[t, q] if np.isfinite(O[t, q]) and O[t, q] > 0 else 1.0) for q, p in pos.items())
                tgt = eq / SLOTS; avail = cash + v50 * (1 - s50 - fee - TAXETF * cm)
                for j in order:
                    if free <= 0:
                        continue
                    o = O[t, j]
                    if not (np.isfinite(o) and o > 0) or o >= LU[t, j] - 1e-9:
                        continue
                    sl = 0.5 * cm * float(tick(o)) / o + xs; px = o * (1 + sl)
                    n = int(min(tgt, avail) / (px * (1 + fee)))
                    if t < odd:
                        n = n // 1000 * 1000
                    if n <= 0:
                        continue
                    if np.isfinite(AMT[t, j]):
                        mx = int(CAPPCT * AMT[t, j] / o)
                        if t < odd:
                            mx = mx // 1000 * 1000
                        n = min(n, mx)
                        if n <= 0:
                            continue
                    f = max(mf, n * px * fee) if fee > 0 else 0.0; cst = n * px + f
                    if cst > avail + 1e-6:
                        continue
                    avail -= cst; cash -= cst
                    pos[j] = dict(v=n * o, e=t, cost=cst, flag=False, proc=0.0, new=True)
                    free -= 1
            if cash < 0:
                v50 -= -cash / (1 - s50 - fee - TAXETF * cm); cash = 0.0
            elif cash > 0:
                v50 += cash * (1 - s50 - fee); cash = 0.0
            v50 *= E50C[t] / E50O[t]
            tot = 0.0
            for j, p in pos.items():
                p['v'] = p['v'] * C[t, j] / O[t, j] if p['new'] else p['v'] * (1 + R[t, j]); p['new'] = False; tot += p['v']
            nav[t] = v50 + cash + tot
            for j, p in pos.items():
                if not p['flag'] and t - p['e'] + 1 >= H:
                    p['flag'] = True
        for j, p in pos.items():
            log.append((COLS[j], p['e'], T - 1, p['cost'], p['proc'] + p['v'], 'open_end'))
        lg = pd.DataFrame(log, columns=['code', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why'])
        lg['ent_date'] = IDX[lg['ent_t']]; lg['exit_date'] = IDX[lg['exit_t']]; lg['ret'] = lg['proceeds'] / lg['cost'] - 1; lg['pnl'] = lg['proceeds'] - lg['cost']
        return pd.Series(nav[t0:], index=IDX[t0:]), lg

    def seg(nav, a, b):
        pa, pb = pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end')
        w = nav.index[(nav.index >= pa) & (nav.index <= pb)]; pre = nav.index[nav.index < w[0]]
        x = nav.loc[(pre[-1] if len(pre) else w[0]):w[-1]]; r = x.pct_change().iloc[1:]
        g = (1 + r).prod(); dd = (x / x.cummax() - 1).min()
        return dict(CAGR=float(g ** (245 / len(r)) - 1), MDD=float(dd), sharpe=float(r.mean() / r.std() * math.sqrt(245)))

    off = pd.read_csv(AG / 'new04/nav_main.csv.gz', parse_dates=['date']).set_index('date')
    otr = pd.read_csv(AG / 'new04/trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
    res = dict(n_events=len(EV), n_first=int(EV['first'].sum()), n_rebuilt=len(rebt), n_rebuilt_ok=int(sum(x[4] for x in rebt)), cells={})
    navs = {}
    for name, fo, H, cm in (('FIRST_H20', True, 20, 1.0), ('FIRST_H20_x2', True, 20, 2.0), ('ALL_H20', False, 20, 1.0), ('ALL_H120', False, 120, 1.0), ('FIRST_H120', True, 120, 1.0)):
        sig, rk, det = signals(fo)
        nav, lg = sim(sig, rk, H, cm)
        navs[name] = nav
        o = off[name].reindex(nav.index)
        dif = (nav.round(2) - o).abs()
        rep = {s_: dict(mine=seg(nav, *w), official=seg(o, *w)) for s_, w in (('train', ('2008-01', '2019-03')), ('valid', ('2019-04', '2026-10')), ('full', ('2008-01', '2026-10')))}
        rep['max_abs_nav_diff'] = float(dif.max()); rep['n_days_diff_gt_1'] = int((dif > 1).sum()); rep['n_trades'] = len(lg)
        if name == 'ALL_H120':
            lg.drop(columns=['ent_t', 'exit_t']).to_csv(OUT / 'recompute_trades_ALL_H120.csv', index=False, float_format='%.4f')
        if name == 'FIRST_H20':
            lg.drop(columns=['ent_t', 'exit_t']).to_csv(OUT / 'recompute_trades_FIRST_H20.csv', index=False, float_format='%.4f')
            m = lg.merge(otr, on=['code', 'ent_date'], how='outer', suffixes=('_mine', '_off'), indicator=True)
            rep['trade_match'] = m['_merge'].value_counts().to_dict()
            both = m[m['_merge'] == 'both']
            rep['trade_max_abs_proceeds_diff'] = float((both['proceeds_mine'] - both['proceeds_off']).abs().max())
            rep['trade_exit_date_mismatch'] = int((both['exit_date_mine'] != both['exit_date_off']).sum())
            vb = lg[lg['ent_date'] >= '2019-04-01']
            rep['valid_trades'] = dict(n=len(vb), mean_ret=float(vb['ret'].mean()), median_ret=float(vb['ret'].median()), win=float((vb['ret'] > 0).mean()), pnl=float(vb['pnl'].sum()))
            rep['full_trades'] = dict(n=len(lg), mean_ret=float(lg['ret'].mean()), median=float(lg['ret'].median()), win=float((lg['ret'] > 0).mean()))
            det.to_csv(OUT / 'event_first_detail.csv', index=False)
        res['cells'][name] = rep
    e50 = off['e50']
    res['e50'] = {s_: seg(e50, *w) for s_, w in (('train', ('2008-01', '2019-03')), ('valid', ('2019-04', '2026-10')), ('full', ('2008-01', '2026-10')))}
    # 事件抽樣（每 ~25 件取 1，共 ≥15 件）：主旨、發布日時間、進場日、進場開盤、出場日與開盤（若有成交）
    EV.to_csv(OUT / 'event_list_mine.csv', index=False)
    pd.DataFrame(rebt, columns=['code', 'date', 'ref', 'r', 'ok']).to_csv(OUT / 'rebuilt_mine.csv', index=False, float_format='%.6f')
    pd.DataFrame(navs).to_csv(OUT / 'recompute_nav.csv', float_format='%.2f')
    (OUT / 'recompute_summary.txt').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))


if __name__ == '__main__':
    main()
