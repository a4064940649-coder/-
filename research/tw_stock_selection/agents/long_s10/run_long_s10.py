#!/usr/bin/env python3
"""LONG-S10 正式執行（只跑一次；results.json 存在就拒跑）。python3 -I -B run_long_s10.py [--dry]
--dry：引擎換成合成亂數淨值（看不到任何真實帳戶報酬），只測試彙總與寫檔；輸出寫 scratchpad/long_s10/dry，驗收略過。
規格：PREREG.txt（sha256 見 PREREG.sha256）。"""
import sys, json, time, hashlib, resource, gc, zlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s10long as SL                                            # noqa: E402
from s10long import T, K, LB, s10lib, EXITS, NEW, CELLS, PATHS, MAIN, SEGS, SEG_NAME, BEARS   # noqa: E402

DRY = '--dry' in sys.argv
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s10')
OUT = (SCR / 'dry') if DRY else HERE
CK = SCR / ('ckpt_dry' if DRY else 'ckpt')
N_TRIALS = 4375
AG = HERE.parent
REFS = {'../long_tool/longtool.py': '0c449f85784d5621a3b4d6697cee170814edd8e1e51ab5a3461c93b84559ce03',
        '../long_base_v3/longlib.py': 'f58b2860e35f8c835df4c8b309a72ac074b8012f1807a6034fd74ba071093c8d',
        '../long_base_v3/base_daily_v3.csv.gz': 'b35f48f5c823dad8f774e6a2d95f8260641e94f359d8eb1d47308f22ba18f4f8',
        '../long_base_v3/base_daily_v3_x2.csv.gz': '7492672ddf5ef406dfd275c4dae213587be5c681b7f4b48f772d1a8107a2a458',
        '../long_base_v3/base_daily_v2.csv.gz': '76109193f3bfdbd3a9726c1a650f12a26e42e798aca32618b8b985db590b2e32',
        '../s75_continuous_2008_2026/s75lib.py': '9f0ffd610242eb1bcdca2d5a261ff03eac4d424377f65494a1d06190971c505d',
        '../s10_exit_details/s10lib.py': 'bcefa250c1d154fcf21e530b195c6e3ffda3f9d8e58c7c8067b01b4b6d49696e',
        '../s2_surge_strict_details/s2lib.py': 'c1636326d0817bab9c9480513d40b7443506c5a678bd1104d0a60e0ea6fed130',
        '../long_s57/nav_main.csv.gz': 'b16df1c695039bbc664144e414d50d5bbc79cffabfe906a5febe26ea5480806f'}
SETS = {'v3': dict(version='v3', cost='strict', min_frac=0.5), 'mf045': dict(version='v3', cost='strict', min_frac=0.45),
        'mf055': dict(version='v3', cost='strict', min_frac=0.55), 'x125': dict(version='v3', cost='x125', min_frac=0.5),
        'x2': dict(version='v3', cost='x2', min_frac=0.5), 'v2': dict(version='v2', cost='strict', min_frac=0.5)}
T0 = time.time()
LOG = []
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
NRUN = [0]


def log(*a):
    s = f'[{time.strftime("%H:%M:%S", time.gmtime())} {time.time() - T0:7.1f}s {rss()}MB] ' + ' '.join(str(x) for x in a)
    print(s, flush=True); LOG.append(s)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / 'run_log.txt', 'a') as f:
        f.write(s + '\n')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def gate():
    if not DRY:
        assert not (HERE / 'results.json').exists(), 'results.json 已存在：正式跑只跑一次，拒跑'
    h = (HERE / 'PREREG.sha256').read_text().split()[0]
    assert sha(HERE / 'PREREG.txt') == h, 'PREREG.txt sha256 不符'
    if not DRY:
        for ln in (HERE / 'CODE.sha256').read_text().splitlines():
            if ln.strip():
                hh, fn = ln.split()[:2]
                assert sha(HERE / fn) == hh, f'CODE.sha256 不符：{fn}'
    for p, hh in REFS.items():
        assert sha(HERE / p) == hh, f'引用檔 sha256 不符：{p}'


# ---------------------------------------------------------------- 乾跑假引擎（合成淨值；不碰真實帳戶）
def fake_sim(P, S, U, **kw):
    key = repr((kw['capital'], kw['sizing'], kw['cost']['cmult'], kw['min_frac'], kw.get('trail'), kw.get('trail_daily'), kw.get('requal'),
                int(S['X'][P.t0:P.t0 + 400].sum()), int(S['info'][0]['k']), len(kw['block'])))
    rng = np.random.default_rng(zlib.crc32(key.encode()))
    idx = P.IDX[P.t0:P.T]
    r = rng.normal(0.0006, 0.012, len(idx)); r[0] = 0
    nav = pd.Series(kw['capital'] * np.cumprod(1 + r), index=idx)
    n = 40
    e = np.sort(rng.integers(P.t0 + 5, P.T - 30, n)); x = e + rng.integers(2, 25, n)
    j = rng.integers(0, P.N, n)
    why = rng.choice(['rule', 'ma_daily', 'trail', 'requal'], n); why[-1] = 'open_end'
    cost = rng.uniform(5e4, 1.5e5, n); proc = cost * (1 + rng.normal(0.02, 0.2, n))
    lg = pd.DataFrame(dict(j=j, sig_t=e - 1, ent_t=e, exit_t=x, cost=cost, proceeds=proc, why=why, shares=np.full(n, 1000)))
    lg['code'] = P.COLS[lg['j'].to_numpy()]; lg['ret'] = lg['proceeds'] / lg['cost'] - 1; lg['pnl'] = lg['proceeds'] - lg['cost']
    lg['hold_days'] = lg['exit_t'] - lg['ent_t']
    st = dict(buy_val=3e7, sell_val=3e7, fee=1e5, tax=1e5, slip=1e5, e50_cost=1e4, sell_defer_limdn=0, n_buy=n, blk_min=0, blk_lot=0, sell_partial_cap=0)
    return nav, lg, st


# ---------------------------------------------------------------- 執行一組（20 條）
def run_group(setname, eid, cell):
    fn = CK / f'{setname}__{eid}__{cell}.json'
    if fn.exists():
        d = json.loads(fn.read_text())
        navs = None
        if setname == 'v3':
            z = np.load(CK / f'{setname}__{eid}__{cell}.npz'); navs = {tuple(map(float, k.split('_'))): z[k] for k in z.files}
            d['main_lg'] = pd.read_pickle(CK / f'{setname}__{eid}__{cell}.pkl')
        d['main_nav'] = pd.read_pickle(CK / f'{setname}__{eid}__{cell}_main.pkl')
        log('接續（讀 ckpt）', setname, eid, cell)
        d['navs'] = navs
        return d
    cfg = SETS[setname]
    out = dict(stats=[], main=None)
    navs = {}
    for (s, c) in PATHS:
        nav, lg, st = SL.myrun(eid, cell, version=cfg['version'], cost=cfg['cost'], shift=s, capital=c, min_frac=cfg['min_frac'])
        NRUN[0] += 1
        out['stats'].append(SL.stats(nav))
        if setname == 'v3':
            navs[(s, c)] = np.round(nav.to_numpy(float), 2)
        if (s, c) == MAIN:
            lgm = lg[['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'shares', 'code', 'ret', 'pnl', 'hold_days']].copy()
            out['main'] = dict(stats={k: (float(v) if isinstance(v, (int, float, np.integer, np.floating)) else None) for k, v in st.items()
                                      if isinstance(v, (int, float, np.integer, np.floating))},
                               n_trades=int(len(lg)), n_closed=int((lg['why'] != 'open_end').sum()),
                               why=lg['why'].value_counts().to_dict(), hold_mean=float(lg.loc[lg['why'] != 'open_end', 'hold_days'].mean()),
                               nav_mean=float(nav.mean()), years=float((nav.index[-1] - nav.index[0]).days / 365.25))
            out['main_nav'] = nav.copy()
            if setname == 'v3':
                out['main_lg'] = lgm
        del nav, lg, st
    CK.mkdir(parents=True, exist_ok=True)
    if setname == 'v3':
        np.savez(CK / f'{setname}__{eid}__{cell}.npz', **{f'{s}_{c}': v for (s, c), v in navs.items()})
        out['main_lg'].to_pickle(CK / f'{setname}__{eid}__{cell}.pkl')
    out['main_nav'].to_pickle(CK / f'{setname}__{eid}__{cell}_main.pkl')
    fn.write_text(json.dumps({k: v for k, v in out.items() if k in ('stats', 'main')}, ensure_ascii=False))
    out['navs'] = navs if setname == 'v3' else None
    gc.collect()
    return out


# ---------------------------------------------------------------- 驗收
def accept(P):
    A = {}
    nav0, lg0, st0 = SL.myrun('E0', 'W10_70')
    base = LB.base_nav('v3', 'strict')
    def cents_eq(a, b):
        same = a.index.equals(b.index)
        return dict(same_index=bool(same), max_abs_cents=float((a.round(2) - b.round(2)).abs().max()) if same else None,
                    ok=bool(same and (a.round(2) - b.round(2)).abs().max() == 0))
    A['A0_v3'] = cents_eq(nav0, base)
    A['A0_v3'].update(final=float(nav0.iloc[-1]), cagr_cal=float(SL.stats(nav0)['full_cal']), mdd=float(SL.mdd_arr(nav0.to_numpy())), n_trades=int(len(lg0)))
    assert SL.COSTD['x2'] == SL.COSTS['strict_x2'], 'x2 成本字典不符'
    n2, _, _ = SL.myrun('E0', 'W10_70', cost='x2'); A['A0_x2'] = cents_eq(n2, LB.base_nav('v3', 'x2'))
    nv2, _, _ = SL.myrun('E0', 'W10_70', version='v2'); A['A0_v2'] = cents_eq(nv2, LB.base_nav('v2', 'strict'))
    r = T.run()
    A['A1_W10'] = dict(ok=bool(np.array_equal(nav0.to_numpy(), r.nav.to_numpy()) and len(lg0) == len(r.trades)
                              and np.array_equal(lg0['pnl'].to_numpy(), r.trades['pnl'].to_numpy())), n=int(len(r.trades)))
    nw, lgw, _ = SL.myrun('E0', 'WN_70'); rw = T.run(sizing='WN')
    A['A1_WN'] = dict(ok=bool(np.array_equal(nw.to_numpy(), rw.nav.to_numpy()) and len(lgw) == len(rw.trades)), n=int(len(rw.trades)))
    del r, rw
    A['A2'] = {f'shift{s}': int(SL.get_sig('B2', s)['A2_mismatch']) for s in K.SHIFTS}
    A['A2']['ok'] = all(v == 0 for v in A['A2'].values())
    a3 = {}
    for lab, eid, ov in (('trail1.0_daily', 'TS15', dict(trail=1.0)), ('trail1.0_sig', 'TS15M', dict(trail=1.0)), ('requal1e4', 'RQ6', dict(requal=10000)),
                         ('DMA60_X=E0', 'DMA60', dict(X='E0'))):
        nn, ll, _ = SL.myrun(eid, 'W10_70', override=ov)
        a3[lab] = bool(np.array_equal(nn.to_numpy(), nav0.to_numpy()) and len(ll) == len(lg0))
    A['A3'] = dict(a3, ok=all(a3.values()))
    for k in ('A0_v3', 'A0_x2', 'A0_v2', 'A1_W10', 'A1_WN', 'A2', 'A3'):
        log('驗收', k, A[k])
    return A, nav0


def audits(P):
    """A4／A5：主路徑 DMA60、DMA60_lit、TS15、TS25（兩格）每日型出場逐筆重算＋停牌／除權息。"""
    ma60 = SL.K.stlib.rmean(P.G, 60) if hasattr(SL.K, 'stlib') else s10lib.stlib.rmean(P.G, 60)
    ex = SL.exright_mask(P)
    sg = SL.get_sig('B2', 0)
    out = {}; dfs = {}
    for eid in ('DMA60', 'DMA60_lit', 'TS15', 'TS25'):
        for cell in CELLS:
            nav, lg, st = SL.myrun(eid, cell)
            a = SL.audit_daily(P, lg, eid, sg, ma60, ex)
            dfs[(eid, cell)] = (a.pop('_df', None), lg)
            out[f'{eid}|{cell}'] = a
            log('A4/A5', eid, cell, {k: a[k] for k in ('n', 'cond_bad', 'late', 'late_cap', 'on_suspend', 'on_exright', 'g_mismatch')})
    ok4 = all(v['cond_bad'] == 0 for v in out.values())
    ok5 = all(out[f'{e}|{c}']['on_suspend'] == 0 for e in ('DMA60', 'TS15', 'TS25') for c in CELLS)
    # 三個事件
    ev = []
    lgd = dfs[('DMA60', 'W10_70')][1]
    traded = SL._C['traded']
    found_ex = found_su = None
    for r in lgd.itertuples():
        j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
        if found_ex is None:
            hit = np.flatnonzero(ex[e:xt, j])
            if len(hit):
                found_ex = (j, e + int(hit[0]), r)
        if found_su is None:
            hit = np.flatnonzero(~traded[e:xt, j])
            if len(hit):
                found_su = (j, e + int(hit[0]), r)
        if found_ex and found_su:
            break
    for lab, f in (('持有期內推定除權息日（DMA60 × W10_70 主路徑）', found_ex), ('持有期內停牌日（DMA60 × W10_70 主路徑）', found_su)):
        if f is not None:
            j, t, r = f
            ev.append(dict(event=lab, code=str(P.COLS[j]), day=str(P.IDX[t].date()), ent=str(P.IDX[int(r.ent_t)].date()), exit=str(P.IDX[int(r.exit_t)].date()),
                           why=str(r.why), marked_that_day=False if (r.why == 'ma_daily' and int(r.exit_t) - 1 == t) else None, days=SL.show_days(P, j, t, ma60)))
    dl = dfs[('DMA60_lit', 'W10_70')][0]
    if dl is not None and len(dl) and dl['on_suspend'].any():
        rr = dl[dl['on_suspend']].iloc[0]
        ev.append(dict(event='DMA60_lit 在停牌日觸發（主口徑 DMA60 不會）', code=rr['code'], day=rr['mark'], ent=rr['ent'], exit=rr['exit'],
                       days=SL.show_days(P, int(rr['j']), int(rr['mark_t']), ma60)))
    else:
        lgd2 = dfs[('DMA60', 'WN_70')][1]
        for r in lgd2.itertuples():
            j, e, xt = int(r.j), int(r.ent_t), int(r.exit_t)
            hit = np.flatnonzero(~traded[e:xt, j])
            if len(hit) and (found_su is None or str(P.COLS[j]) != str(P.COLS[found_su[0]])):
                t = e + int(hit[0])
                ev.append(dict(event='持有期內停牌日（DMA60 × WN_70 主路徑，另一筆）', code=str(P.COLS[j]), day=str(P.IDX[t].date()),
                               ent=str(P.IDX[e].date()), exit=str(P.IDX[xt].date()), why=str(r.why), days=SL.show_days(P, j, t, ma60)))
                break
    return dict(audit=out, A4_ok=bool(ok4), A5_ok=bool(ok5), events=ev), dfs, ma60


# ---------------------------------------------------------------- 彙總
def col(S, eid, cell, seg, key='cagr'):
    return np.array([x[seg][key] for x in S[(eid, cell)]])


def labels(S, segs=tuple(SEGS)):
    L = {}
    for v in NEW:
        for c in CELLS:
            for sg_ in segs:
                da = SL.pair(col(S, v, c, sg_), col(S, 'E0', c, sg_))
                dd = SL.pair(col(S, v, c, sg_, 'mdd'), col(S, 'E0', c, sg_, 'mdd'))
                L.setdefault(v, {}).setdefault(c, {})[sg_] = dict(ret=SL.ret_label(da), dd=SL.dd_label(dd, da))
    return L


def verdict(L, Lmf=None, trseg='TR'):
    good = lambda LL, v, s: all(LL[v][c][s]['ret']['label'] == '好' for c in CELLS)
    cand = [v for v in NEW if good(L, v, trseg)]
    st = {}
    for v in cand:
        if not good(L, v, 'VA'):
            st[v] = '只在訓練段較好，驗證不確認'
        elif Lmf is None:
            st[v] = '訓練、驗證兩格都好（本口徑不做 min_frac 步驟）'
        elif all(good(Lm, v, s) for Lm in Lmf for s in (trseg, 'VA')):
            st[v] = '長期穩定地比較好'
        else:
            st[v] = '長期較好但對最小買進門檻敏感'
    passed = [v for v, s in st.items() if s == '長期穩定地比較好']
    overall = ('通過：' + '、'.join(passed) + ' 列為後續候選（不改預設，須另立題並上 XQ 測）') if passed else '不通過：維持現行出場（E0）'
    mt, mv = good(L, 'MANO', trseg), good(L, 'MANO', 'VA')
    mano = '長期確認' if (mt and mv) else ('長期不確認：好處只在 2019 年後' if mv else '長期不支持：建議撤銷「可選」')
    bad = {s: [c for c in CELLS if L['MANO'][c][s]['ret']['label'] == '差'] for s in (trseg, 'VA')}
    return dict(train_seg=trseg, candidates=cand, status=st, overall=overall, MANO=mano, MANO_bad_cells=bad)


def family(S, segs=tuple(SEGS)):
    F = {}
    for c in CELLS:
        for sg_ in segs:
            med = {e: float(np.median(col(S, e, c, sg_))) for e in EXITS}
            mdd = {e: float(np.median(col(S, e, c, sg_, 'mdd'))) for e in EXITS}
            allp = np.concatenate([col(S, e, c, sg_) for e in EXITS])
            fm = float(np.median(list(med.values())))
            p3 = (med['E0'] - fm) * 100
            F.setdefault(c, {})[sg_] = dict(median_by_exit=med, mdd_median_by_exit=mdd, family_median=fm, family_min=min(med.values()), family_max=max(med.values()),
                                            argmin=min(med, key=med.get), argmax=max(med, key=med.get), pool220_median=float(np.median(allp)),
                                            pool220_p10=float(np.percentile(allp, 10)), P3_pp=p3, P3_edge=bool(abs(p3 - 3) < 0.005), optimistic=bool(p3 >= 3),
                                            rank_ret=SL.rank_of(med, 'E0', True), rank_mdd=SL.rank_of(mdd, 'E0', True))
    return F


def fam_verdict(F):
    o = {}
    for c in CELLS:
        a, b = F[c]['TR']['optimistic'], F[c]['VA']['optimistic']
        o[c] = '現行出場被挑過（偏樂觀）' if (a and b) else ('沒被挑過' if not (a or b) else '兩段不一致')
    best = {}
    for s in ('TR', 'VA', 'FULL', 'H1', 'H2', 'V1', 'V2', 'D5'):
        r = [F[c][s]['rank_ret'] for c in CELLS]
        best[s] = '是' if all(x == 1 for x in r) else ('前段' if all(x <= 3 for x in r) else '不是')
    o['E0_is_best'] = best
    return o


def train_best(S, L):
    sc = {v: float(np.mean([L[v][c]['TR']['ret']['med'] for c in CELLS])) for v in NEW}
    vs = max(sc, key=sc.get)
    va_rank = {}
    for c in CELLS:
        med = {e: float(np.median(col(S, e, c, 'VA'))) for e in EXITS}
        va_rank[c] = SL.rank_of(med, vs, True)
    sp = {}
    for c in CELLS:
        tr = [float(np.median(col(S, e, c, 'TR'))) for e in EXITS]; va = [float(np.median(col(S, e, c, 'VA'))) for e in EXITS]
        sp[c] = SL.spearman(tr, va)
    return dict(v_star=vs, train_score=sc, VA_labels={c: L[vs][c]['VA']['ret'] for c in CELLS}, VA_rank=va_rank, spearman_TR_VA=sp)


def stop_rule(L, segs=('TR', 'VA', 'H1', 'H2', 'V1', 'V2', 'FULL', 'D5')):
    o = {}
    for s in segs:
        n = {v: sum(1 for c in CELLS if L[v][c][s]['dd']['label'] != '不能') for v in ('TS15', 'TS25')}
        o[s] = '能' if max(n.values()) == 2 else ('部分' if max(n.values()) == 1 else '不能')
    o['long'] = '能（長期）' if (o['TR'] == '能' and o['VA'] == '能') else ('只在一段' if '能' in (o['TR'], o['VA']) else '不能')
    return o


def bear_tables(S):
    B = {}
    for c in CELLS:
        for e in EXITS:
            for k in BEARS:
                v = np.array([x['bears'][k] for x in S[(e, c)]]); u = np.array([x['uw'][k]['depth'] for x in S[(e, c)]])
                d = dict(median=float(np.median(v)), uw_median=float(np.median(u)), main=float(S[(e, c)][PATHS.index(MAIN)]['bears'][k]),
                         uw_main=S[(e, c)][PATHS.index(MAIN)]['uw'][k])
                if e != 'E0':
                    v0 = np.array([x['bears'][k] for x in S[('E0', c)]]); u0 = np.array([x['uw'][k]['depth'] for x in S[('E0', c)]])
                    d['vsE0'] = SL.bear_label((v - v0) * 100); d['uw_vsE0'] = SL.bear_label((u - u0) * 100)
                B.setdefault(c, {}).setdefault(e, {})[k] = d
    return B


def concentration(P, lgs):
    o = {}
    for c in CELLS:
        b = lgs[('E0', c)].groupby('code')['pnl'].sum()
        for v in NEW:
            a = lgs[(v, c)].groupby('code')['pnl'].sum()
            d = a.sub(b, fill_value=0.0)
            tot = float(d.sum())
            ds = d.sort_values(ascending=(tot < 0))
            top = ds.head(5)
            o.setdefault(c, {})[v] = dict(total_pnl_diff=tot, top5=[(str(k), float(x)) for k, x in top.items()],
                                          share_top1=float(top.iloc[0] / tot) if tot else None, share_top3=float(top.head(3).sum() / tot) if tot else None)
    return o


def posthoc(P, lgs, dfs, ma60):
    sg = SL.get_sig('B2', 0)
    sr = np.flatnonzero(sg['sigrows']); X0 = sg['XV']['E0']; XM = sg['XV']['MANO']
    E50 = P.E50; G = P.G
    o = {}
    for c in CELLS:
        lg = lgs[('E0', c)]; rows = []
        for r in lg[lg['why'] == 'rule'].itertuples():
            j, xt = int(r.j), int(r.exit_t)
            ks = sr[sr < xt]
            if not len(ks):
                continue
            k = int(ks[-1]); kn = sr[sr > k]
            if not len(kn):
                continue
            kn = int(kn[0])
            ex = float(G[kn, j] / G[k, j] - E50[kn] / E50[k])
            rows.append(dict(k=k, ma_only=bool(X0[k, j] and not XM[k, j]), ex=ex))
        df = pd.DataFrame(rows)
        blk = {}
        for lab, m in (('ma_only', df['ma_only']), ('rank_out', ~df['ma_only'])):
            for per, pm in (('TR', df['k'] < np.searchsorted(P.IDX.values, np.datetime64('2019-01-01'))), ('VA', df['k'] >= np.searchsorted(P.IDX.values, np.datetime64('2019-01-01')))):
                x = df.loc[m & pm, 'ex']
                blk[f'{lab}|{per}'] = dict(n=int(len(x)), mean=float(x.mean()) if len(x) else None, median=float(x.median()) if len(x) else None,
                                           pos_share=float((x > 0).mean()) if len(x) else None)
        o.setdefault(c, {})['E0_rule_sales'] = blk
        for eid in ('DMA60', 'TS15', 'TS25'):
            df2 = dfs[(eid, c)][0]
            ex = []
            if df2 is not None and len(df2):
                for r in df2.itertuples():
                    if r.mark_t is None or (isinstance(r.mark_t, float) and np.isnan(r.mark_t)):
                        continue
                    m = int(r.mark_t); kn = sr[sr > m]
                    if not len(kn):
                        continue
                    kn = int(kn[0]); ex.append(float(G[kn, r.j] / G[m, r.j] - E50[kn] / E50[m]))
            x = pd.Series(ex, dtype=float)
            o[c][f'{eid}_daily_sales'] = dict(n=int(len(x)), mean=float(x.mean()) if len(x) else None, median=float(x.median()) if len(x) else None,
                                              pos_share=float((x > 0).mean()) if len(x) else None)
    return o


def trim_report(rep):
    keys = ('CAGR', 'CAGR_cal', 'maxDD', 'dd_peak', 'dd_trough', 'sharpe', 'calmar', 'dsr')
    o = dict(seg={s: {k: x[k] for k in keys} for s, x in rep['seg'].items()}, train_valid={s: {k: x[k] for k in keys} for s, x in rep['train_valid'].items()},
             bears={k: x['mdd'] for k, x in rep['bears'].items()}, yearly=rep['yearly'], n_trials=rep['n_trials'])
    if 'vs_bench' in rep:
        o['vs_E0'] = rep['vs_bench']
    return o


def main():
    gate()
    if DRY:
        SL.SIM['f'] = fake_sim
        import shutil
        shutil.rmtree(OUT, ignore_errors=True); shutil.rmtree(CK, ignore_errors=True)
    (OUT).mkdir(parents=True, exist_ok=True)
    log('開始', 'DRY' if DRY else '正式', 'N_TRIALS', N_TRIALS)
    P, U = SL.setup()
    R = dict(meta=dict(dry=DRY, n_trials=N_TRIALS, prereg_sha=sha(HERE / 'PREREG.txt'), engine_sha=T.SRC_SHA, refs=REFS, hooks='none（H=None，不用 longtool 掛勾）'))
    if not DRY:
        A, nav0 = accept(P)
        if not all(A[k]['ok'] for k in ('A0_v3', 'A0_x2', 'A0_v2', 'A1_W10', 'A1_WN', 'A2', 'A3')):
            log('驗收不過，停止', A); raise SystemExit(2)
        AU, dfs, ma60 = audits(P)
        if not (AU['A4_ok'] and AU['A5_ok']):
            log('A4/A5 不過，停止', {k: (v['cond_bad'], v['on_suspend']) for k, v in AU['audit'].items()}); raise SystemExit(3)
        R['acceptance'] = A
    else:
        log('乾跑：驗收略過')
        AU, dfs, ma60 = audits(P)
        R['acceptance'] = 'dry: skipped'
    R['audit_A4_A5'] = dict(AU, audit={k: {kk: vv for kk, vv in v.items()} for k, v in AU['audit'].items()})
    # ---- 主迴圈
    SS = {s: {} for s in SETS}; MAINS = {s: {} for s in SETS}; LGS = {}; NAVP = {}; MAINNAV = {}
    groups = [('v3', e, c) for e in EXITS + ['DMA60_lit'] for c in CELLS] + [(s, e, c) for s in ('mf045', 'mf055', 'x125', 'x2', 'v2') for e in EXITS for c in CELLS]
    for (s, e, c) in groups:
        g = run_group(s, e, c)
        SS[s][(e, c)] = g['stats']; MAINS[s][(e, c)] = g['main']
        if s == 'v3':
            LGS[(e, c)] = g['main_lg']; NAVP[(e, c)] = g['navs']
        else:
            MAINNAV[f'{s}|{e}|{c}'] = g['main_nav']
        log('組', s, e, c, 'runs', NRUN[0])
        if rss() > 6500:
            log('記憶體超過 6.5GB，停止'); raise SystemExit(4)
    idx = P.IDX[P.t0:P.T]
    for (e, c), nv in NAVP.items():
        MAINNAV[f'v3|{e}|{c}'] = pd.Series(nv[MAIN], index=idx) if nv is not None else None
    # 主路徑淨值（重跑主路徑取真值：npz 存的是到分）
    mainnav_full = {}
    for e in EXITS + ['DMA60_lit']:
        for c in CELLS:
            n, _, _ = SL.myrun(e, c); NRUN[0] += 1
            mainnav_full[(e, c)] = n
    # A6：自寫統計對 longlib
    a6 = 0.0
    for e in EXITS:
        for c in CELLS:
            n = mainnav_full[(e, c)]; st = SL.stats(n)
            for k in ('TR', 'VA', 'FULL', 'H1', 'H2'):
                a, b = SEGS[k]; w = LB.window(n, a, b)
                a6 = max(a6, abs(w['CAGR'] - st[k]['cagr']), abs(w['maxDD'] - st[k]['mdd']))
            bb = LB.bears(n)
            for k in BEARS:
                a6 = max(a6, abs(bb[k]['mdd'] - st['bears'][k]))
    log('A6 自寫統計對 longlib 最大差', a6)
    if not DRY and a6 >= 1e-10:
        log('A6 不過，停止'); raise SystemExit(5)
    R['A6_max_diff'] = a6
    # A7
    try:
        s57 = pd.read_csv(HERE / '../long_s57/nav_main.csv.gz', usecols=['date', 'v3_strict|D_MA'], parse_dates=['date']).set_index('date')['v3_strict|D_MA']
        nl = mainnav_full[('DMA60_lit', 'W10_70')]
        same = nl.index.equals(s57.index)
        R['A7_DMA60_lit_vs_S57_D_MA'] = dict(same_index=bool(same), max_abs_cents=float((nl.round(2) - s57.round(2)).abs().max()) if same else None)
    except Exception as ex:                                                  # 資訊，不擋
        R['A7_DMA60_lit_vs_S57_D_MA'] = dict(error=str(ex))
    log('A7', R['A7_DMA60_lit_vs_S57_D_MA'])
    # ---- MASK 主路徑、禁買 5 筆
    bench = T.bench_nav(); bst = SL.stats(bench)
    mask = {}
    for e in EXITS:
        for c in CELLS:
            n, _, _ = SL.myrun(e, c, rule='MASK'); NRUN[0] += 1
            mask[(e, c)] = SL.stats(n); MAINNAV[f'MASK|{e}|{c}'] = n
    SL.drop_sig('MASK')
    blockst = {}
    for e in EXITS:
        for c in CELLS:
            lg = LGS[(e, c)]
            x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(5)
            blk = {}
            for r in x.itertuples():
                blk.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
            n, _, _ = SL.myrun(e, c, block=blk); NRUN[0] += 1
            blockst[(e, c)] = dict(stats=SL.stats(n), blocked=[(str(r.code), int(r.ent_t), int(r.exit_t), float(r.pnl)) for r in x.itertuples()])
            MAINNAV[f'block5|{e}|{c}'] = n
    log('MASK、禁買完成 runs', NRUN[0])
    # ---- 彙總
    Lab = {s: labels(SS[s]) for s in ('v3', 'mf045', 'mf055', 'x125', 'x2', 'v2')}
    Llit = {}
    for c in CELLS:
        for sg_ in SEGS:
            da = SL.pair(col(SS['v3'], 'DMA60_lit', c, sg_), col(SS['v3'], 'E0', c, sg_)); dd = SL.pair(col(SS['v3'], 'DMA60_lit', c, sg_, 'mdd'), col(SS['v3'], 'E0', c, sg_, 'mdd'))
            Llit.setdefault(c, {})[sg_] = dict(ret=SL.ret_label(da), dd=SL.dd_label(dd, da))
    V = dict(main=verdict(Lab['v3'], [Lab['mf045'], Lab['mf055']], 'TR'),
             DATA05_D5=verdict(Lab['v3'], [Lab['mf045'], Lab['mf055']], 'D5'),
             x125=verdict(Lab['x125'], None), x2=verdict(Lab['x2'], None), v2=verdict(Lab['v2'], None))
    F = {s: family(SS[s]) for s in ('v3', 'x125', 'x2', 'v2')}
    FV = {s: fam_verdict(F[s]) for s in F}
    TB = train_best(SS['v3'], Lab['v3'])
    SR = {s: stop_rule(Lab[s]) for s in ('v3', 'x125', 'x2', 'v2')}
    BT = bear_tables(SS['v3'])
    CONC = concentration(P, LGS)
    PH = posthoc(P, LGS, dfs, ma60)
    # 八項
    eight = {}
    for e in EXITS:
        for c in CELLS:
            m = SS['v3'][(e, c)][PATHS.index(MAIN)]; x2 = SS['x2'][(e, c)][PATHS.index(MAIN)]; bk = blockst[(e, c)]['stats']
            items = dict(VA=m['VA']['cagr'] > bst['VA']['cagr'], FULL=m['FULL']['cagr'] > bst['FULL']['cagr'], x2_VA=x2['VA']['cagr'] > bst['VA']['cagr'],
                         x2_FULL=x2['FULL']['cagr'] > bst['FULL']['cagr'], blk_VA=bk['VA']['cagr'] > bst['VA']['cagr'], blk_FULL=bk['FULL']['cagr'] > bst['FULL']['cagr'],
                         half1=m['half1'] > bst['half1'], half2=m['half2'] > bst['half2'])
            cls = '值得上 XQ 測' if all(items.values()) else ('不值得' if not (items['VA'] or items['FULL']) else '有條件')
            eight[f'{e}|{c}'] = dict(items={k: bool(v) for k, v in items.items()}, n_pass=int(sum(items.values())), cls=cls,
                                    values=dict(VA=m['VA']['cagr'], FULL=m['FULL']['cagr'], x2_VA=x2['VA']['cagr'], x2_FULL=x2['FULL']['cagr'],
                                                blk_VA=bk['VA']['cagr'], blk_FULL=bk['FULL']['cagr'], half1=m['half1'], half2=m['half2']))
    # 主路徑 report（DSR）
    REP = {}
    for e in EXITS + ['DMA60_lit']:
        for c in CELLS:
            REP[f'{e}|{c}'] = trim_report(LB.report(mainnav_full[(e, c)], N_TRIALS, bench=mainnav_full[('E0', c)]))
    # 路徑摘要
    PS = {}
    for s in SETS:
        for (e, c), lst in SS[s].items():
            d = {}
            for sg_ in SEGS:
                v = col(SS[s], e, c, sg_); m = col(SS[s], e, c, sg_, 'mdd')
                d[sg_] = dict(cagr_min=float(v.min()), cagr_median=float(np.median(v)), cagr_max=float(v.max()), mdd_worst=float(m.min()), mdd_median=float(np.median(m)),
                              mdd_best=float(m.max()), main_cagr=float(lst[PATHS.index(MAIN)][sg_]['cagr']), main_mdd=float(lst[PATHS.index(MAIN)][sg_]['mdd']))
            d['full_cal_main'] = lst[PATHS.index(MAIN)]['full_cal']; d['n_beat_0050_VA'] = int(sum(1 for x in lst if x['VA']['cagr'] > bst['VA']['cagr']))
            d['n_beat_0050_TR'] = int(sum(1 for x in lst if x['TR']['cagr'] > bst['TR']['cagr']))
            PS.setdefault(s, {})[f'{e}|{c}'] = d
    MI = {}
    for (e, c), m in MAINS['v3'].items():
        st = m['stats']
        turn = (st.get('buy_val', 0) + st.get('sell_val', 0)) / 2 / m['nav_mean'] / m['years']
        costs = (st.get('fee', 0) + st.get('tax', 0) + st.get('slip', 0) + st.get('e50_cost', 0)) / m['nav_mean'] / m['years']
        MI[f'{e}|{c}'] = dict(n_trades=m['n_trades'], n_closed=m['n_closed'], why=m['why'], hold_mean=m['hold_mean'], turnover_oneway=turn, cost_pct_nav=costs,
                              sell_defer_limdn=st.get('sell_defer_limdn'), sell_partial_cap=st.get('sell_partial_cap'), blk_min=st.get('blk_min'), blk_lot=st.get('blk_lot'))
    yearly = {f'{e}|{c}': LB.yearly(mainnav_full[(e, c)]) for e in EXITS + ['DMA60_lit'] for c in CELLS}
    yearly['0050'] = LB.yearly(bench)
    maskd = {f'{e}|{c}': {k: dict(cagr=mask[(e, c)][k]['cagr'], mdd=mask[(e, c)][k]['mdd'], d_cagr_pp=(mask[(e, c)][k]['cagr'] - mask[('E0', c)][k]['cagr']) * 100)
                          for k in ('TR', 'VA', 'FULL', 'H1', 'H2')} for e in EXITS for c in CELLS}
    blkd = {f'{e}|{c}': dict(blocked=blockst[(e, c)]['blocked'], VA=blockst[(e, c)]['stats']['VA']['cagr'], FULL=blockst[(e, c)]['stats']['FULL']['cagr'],
                             TR=blockst[(e, c)]['stats']['TR']['cagr'],
                             d_VA_pp=(blockst[(e, c)]['stats']['VA']['cagr'] - blockst[('E0', c)]['stats']['VA']['cagr']) * 100,
                             d_FULL_pp=(blockst[(e, c)]['stats']['FULL']['cagr'] - blockst[('E0', c)]['stats']['FULL']['cagr']) * 100,
                             d_TR_pp=(blockst[(e, c)]['stats']['TR']['cagr'] - blockst[('E0', c)]['stats']['TR']['cagr']) * 100) for e in EXITS for c in CELLS}
    R.update(verdicts=V, family=F, family_verdict=FV, train_best=TB, stop_rule=SR, labels=Lab, labels_DMA60_lit=Llit, bears=BT, concentration=CONC, posthoc=PH,
             eight=eight, reports=REP, paths=PS, main_info=MI, yearly=yearly, mask_main=maskd, block5_main=blkd,
             bench_0050=dict({k: bst[k] for k in SEGS}, bears=bst['bears'], half1=bst['half1'], half2=bst['half2'], full_cal=bst['full_cal']),
             paths_def=[f'{int(c / 1e4)}萬|+{s}' for (s, c) in PATHS])
    R['meta'].update(n_runs=NRUN[0], runtime_s=round(time.time() - T0, 1), maxrss_mb=rss(), ckpt_reused=[l for l in LOG if '接續' in l])
    # ---- 寫檔
    cols = {'e0050': bench}
    for (e, c), n in mainnav_full.items():
        cols[f'v3|{e}|{c}'] = n
    for k, n in MAINNAV.items():
        if not k.startswith('v3|') and n is not None:
            cols[k] = n
    pd.DataFrame(cols).round(2).to_csv(OUT / 'nav_main.csv.gz', index_label='date', float_format='%.2f')
    pc = {}
    for (e, c), nv in NAVP.items():
        if e == 'DMA60_lit' or nv is None:
            continue
        for (s, cap) in PATHS:
            pc[f'{e}|{c}|{int(cap / 1e4)}萬|+{s}'] = nv[(s, cap)]
    pd.DataFrame(pc, index=idx).to_csv(OUT / 'nav_paths_v3.csv.gz', index_label='date', float_format='%.2f')
    def conv(o):
        if isinstance(o, dict):
            return {str(k): conv(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [conv(v) for v in o]
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, pd.DataFrame):
            return o.to_dict('records')
        return o
    (OUT / 'results.json').write_text(json.dumps(conv(R), ensure_ascii=False, indent=1))
    log('完成', 'runs', NRUN[0], 'secs', round(time.time() - T0, 1), 'maxrss', rss())
    log('主判定', V['main']['overall'], '| MANO', V['main']['MANO'])


if __name__ == '__main__':
    main()
