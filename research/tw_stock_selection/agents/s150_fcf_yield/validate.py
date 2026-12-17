#!/usr/bin/env python3
"""S150 驗證期（凍結後只跑一次）：凍結格 FZ 對 CUR（同引擎全 0050）。判定 T0（取自 FROZEN.txt）＋V1～V4（同 S25）。
判定用：重新起跑（只保留營收月份 ≥ 2021-12 的訊號；起始資金縮放使 2021-12-30 淨值＝名目資金）× 20 條路徑，驗證窗 2021-12-30 → 2026-10-22。
描述用（PREREG 第八節登記，不作判定）：
  a. B-VOL：benchmark/benchlib.judge（v1.5 定版）對凍結格全期連續主跑（100 萬、位移 0）日報酬；p_adj 未有 GOV-02 定版值 → 只能「暫定」。
  b. 與 SURGE（正式 E0）相關：驗證窗重新起跑主跑的日／月報酬相關、減 CUR 後超額相關、兩段空頭、各半組合、持股重疊；對 SURGE 的 20 條路徑成對差。
  c. 其餘 11 格（含主候選）驗證窗 20 條路徑（不作判定）；凍結格「只用法定期限＋1 交易日」時點版（DL）；隨機名次對照 20 次（seed 150）；成本加倍；逐年。
  d. 機制：三個訊號（＋描述用 CAPXY、EY）在各股池、各門檻內每月五分位與前 10 名（等權、含息、訊號日收盤→下一訊號日收盤、不扣成本）；FCF 正負分組；訓練／驗證分開、月 t 值。
results.json 已存在就拒絕重跑。python3 -I -B validate.py"""
import sys, json, hashlib, time, resource, gc, re
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s150lib as L
from s150lib import s10lib, s2lib, stlib

H0 = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
H = H0
DRY = '--dry' in sys.argv                                     # 乾跑：所有因子格名單換成 SURGE（E0，已公開）、機制分組的訊號換成亂數（只測程式），輸出到 scratchpad；不看任何因子格結果
if not DRY:
    for n in ('PREREG', 'FROZEN'):
        assert sha(H / f'{n}.txt') == (H / f'{n}.sha256').read_text().split()[0], f'{n}.txt 與 sha256 不符'
    PRT = (H / 'PREREG.txt').read_text()
    for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', PRT):
        assert sha(H / n) == v, f'{n} 在登記後被改過'
    assert not (H / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次，拒絕重跑'
    FZT = (H / 'FROZEN.txt').read_text()
    FZID = re.search(r'FROZEN_CELL (\S+)', FZT).group(1); T0 = re.search(r'T0_PASS (\S+)', FZT).group(1) == 'True'
else:
    FZID, T0 = L.CELLS[0], False
    H = L.SCR / 'dry'; H.mkdir(parents=True, exist_ok=True)
assert FZID in L.CELLS
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = L.load()
SB = L.FCF(P)
print('載入完成', FZID, T0, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE = P.IDX[P.t0], P.IDX[-1]
TA, TB, D19, D24 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01'), lastb('2024-01-01')
WIN = {'valid': (TB, DE), 'y2022_2023': (TB, D24), 'since2024': (D24, DE), 'since2019': (D19, DE), 'full': (D0, DE), 'train': (TA, TB)}
cg = lambda nav, k: stlib.cagr(nav, *WIN[k])
med = lambda v: float(np.median(v))
bench = pd.Series(P.E50[P.t0:], index=P.IDX[P.t0:])
L0ID = FZID + '|DL'


def signal(c, s, rng=None):
    if DRY and c not in ('E0', 'CUR'):
        return s10lib.make_signal_s10(P, UT, RT, shift=s)       # 乾跑：因子格換成 SURGE 名單（已公開），只測程式路徑
    if c == 'E0':
        return s10lib.make_signal_s10(P, UT, RT, shift=s)
    if c == L0ID:
        return L.make_signal(P, UA, SB, RT, FZID, shift=s, timing='DL')
    return L.make_signal(P, UA, SB, RT, c, shift=s, rng=rng)


UNIV = lambda c: UT if c == 'E0' else UA
# ---- 起始資金縮放（同 S91）
SC = signal('CUR', 0)
n1 = L.sim(P, SC, UA, cap=1e6, fresh=True)[0]
ratio = float(n1.loc[TB] / 1e6)
FCAP = {cap: cap / ratio for cap in L.CAPS}
res = dict(PREREG_sha256='DRY' if DRY else (H / 'PREREG.sha256').read_text().split()[0], FROZEN_sha256='DRY' if DRY else (H / 'FROZEN.sha256').read_text().split()[0], dry=DRY, frozen=FZID, T0_pass=T0,
           meta=dict(start=str(D0.date()), valid_from=str(TB.date()), end=str(DE.date()), fresh_capital_scale=ratio),
           bench_0050_index={k: dict(cagr=cg(bench, k), maxdd=stlib.maxdd(bench, *WIN[k])) for k in WIN}, main={})

# ---- 主跑（位移 0、100 萬）：重新起跑＋全期連續
MAINC = ('CUR', FZID, L0ID, 'E0')
SS0 = {c: signal(c, 0) for c in MAINC}
mainlg, mainnav = {}, {}
for mode in ('fresh', 'cont'):
    fresh = mode == 'fresh'
    cap = FCAP[1e6] if fresh else 1e6
    b0 = TB if fresh else D0
    for c in MAINC:
        nav, lg, st = L.sim(P, SS0[c], UNIV(c), cap=cap, fresh=fresh)
        if len(lg):
            lg['code'] = lg['code'].astype(str)
        mainlg[f'{c}|{mode}'] = lg; mainnav[f'{c}|{mode}'] = nav
        x = lg[lg['ent_date'] >= pd.Timestamp('2022-01-01')] if (fresh and len(lg)) else lg
        ks = ('valid', 'y2022_2023', 'since2024') if fresh else tuple(WIN)
        R = dict(cagr={k: cg(nav, k) for k in ks}, maxdd=stlib.maxdd(nav, b0, DE), seg=L.seg_dd(nav), n_closed=int((x['why'] != 'open_end').sum()) if len(x) else 0,
                 n_all=int(len(x)), avg_stockfrac=float(np.nanmean(st['stockfrac'].loc[b0:].to_numpy())), end_nav=float(nav.iloc[-1]),
                 sharpe=stlib.sharpe(nav, b0, DE))
        if len(x):
            R['top5_share'] = L.top5_share(x, nav.loc[b0:], float(nav.loc[b0]))
            xc = x[x['why'] != 'open_end']
            R['trades'] = dict(win=float((xc['ret'] > 0).mean()), mean=float(xc['ret'].mean()), median=float(xc['ret'].median()), hold_days_mean=float(xc['hold_days'].mean()),
                               tpex_frac=float((xc['market'] == 'tpex').mean()))
        if c in ('CUR', FZID):
            R['costx2'] = {k: cg(L.sim(P, SS0[c], UNIV(c), cap=cap, cost='strict_x2', fresh=fresh)[0], k) for k in ks}
            R['yearly'] = stlib.yearly(nav.loc[b0:], bench)
        res['main'][f'{c}|{mode}'] = R
        del st
    gc.collect()
g_ = res['main']['E0|cont']
assert abs(g_['cagr']['since2019'] - L.TARGET['since2019']) < 1e-9 and g_['n_closed'] == L.TARGET['n_closed'], 'SURGE 主跑與正式數字不符'
print('主跑完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

# ---- V3 禁買：凍結格重新起跑主跑最賺 5 筆（CUR 無個股交易）
BLK, top5 = s2lib.block_from(mainlg[f'{FZID}|fresh'], 5)
res['V3_block'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), pnl=float(r.pnl)) for r in top5.itertuples()]
xf = mainlg[f'{FZID}|fresh']
res['frozen_valid_top10'] = [dict(code=str(r.code), sig=str(r.sig_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), pnl=float(r.pnl), market=str(r.market))
                             for r in xf.sort_values('pnl', ascending=False).head(10).itertuples()]
res['frozen_valid_bottom10'] = [dict(code=str(r.code), sig=str(r.sig_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), pnl=float(r.pnl), market=str(r.market))
                                for r in xf.sort_values('pnl').head(10).itertuples()]

# ---- 與 SURGE 相關（驗證窗重新起跑主跑＋全期連續主跑的訓練窗）
def corr_block(nf, ne, nc, a, b):
    r = nf.loc[a:b].pct_change().dropna(); re_ = ne.loc[a:b].pct_change().dropna(); rc = nc.loc[a:b].pct_change().dropna()
    mo = lambda n: n.loc[a:b].resample('ME').last().pct_change().dropna()
    ex_f, ex_e = r - rc, re_ - rc
    o = dict(daily=float(r.corr(re_)), monthly=float(mo(nf).corr(mo(ne))), daily_excess_vs_cur=float(ex_f.corr(ex_e)),
             monthly_excess_vs_cur=float((mo(nf) - mo(nc)).corr(mo(ne) - mo(nc))), daily_vs_cur=float(r.corr(rc)), surge_vs_cur=float(re_.corr(rc)))
    for nm, w in (('half_frozen_surge', (r + re_) / 2), ('half_cur_surge', (rc + re_) / 2), ('surge', re_), ('frozen', r), ('cur', rc)):
        nv = (1 + w).cumprod()
        o[nm] = dict(cagr=stlib.cagr(nv), maxdd=stlib.maxdd(nv), sharpe=float(w.mean() / w.std() * np.sqrt(252)))
    return o


res['surge_corr'] = dict(valid_fresh=corr_block(mainnav[f'{FZID}|fresh'], mainnav['E0|fresh'], mainnav['CUR|fresh'], TB, DE),
                         train_cont=corr_block(mainnav[f'{FZID}|cont'], mainnav['E0|cont'], mainnav['CUR|cont'], TA, TB),
                         full_cont=corr_block(mainnav[f'{FZID}|cont'], mainnav['E0|cont'], mainnav['CUR|cont'], D0, DE))
segr = {}
for sg in L.SEGV:
    a, b = L.SEGMENTS[sg]
    segr[sg] = {c: dict(ret=float(mainnav[f'{c}|fresh'].loc[a:b].iloc[-1] / mainnav[f'{c}|fresh'].loc[:a].iloc[-1] - 1), dd=L.seg_dd(mainnav[f'{c}|fresh'])[sg]) for c in ('CUR', FZID, 'E0')}
res['surge_bear_segments_fresh'] = segr
lgE = mainlg['E0|fresh']
hold = lambda lg: {(int(t), int(j)) for j, a, b in zip(lg['j'], lg['ent_t'], lg['exit_t']) for t in range(a, b)}
hf, he = hold(xf), hold(lgE)
res['holding_overlap_valid'] = dict(frozen_stockdays=len(hf), surge_stockdays=len(he), common=len(hf & he),
                                    frac_of_frozen=len(hf & he) / max(len(hf), 1), frac_of_surge=len(hf & he) / max(len(he), 1))
del mainlg

# ---- 隨機名次對照（同股池、同出場緩衝；20 次）
rng = np.random.default_rng(150)
draws = [cg(L.sim(P, signal(FZID, 0, rng=rng), UA, cap=FCAP[1e6], fresh=True)[0], 'valid') for _ in range(20)]
v = res['main'][f'{FZID}|fresh']['cagr']['valid']
res['random_rank_control'] = dict(note='同股池、同出場緩衝，名次隨機（seed 150，20 次）；重新起跑主跑（位移 0、100 萬）驗證窗年化', frozen_valid=v,
                                  random_median=med(draws), random_min=float(min(draws)), random_max=float(max(draws)), n_random_below_frozen=int(sum(d < v for d in draws)), draws=draws)
print('隨機對照完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

# ---- 20 條路徑
PCELLS = ('CUR', 'E0', L0ID) + tuple(L.CELLS)
PATH = {f'{c}|fresh': {} for c in PCELLS}
PATH[f'{FZID}|fresh_blk'] = {}; PATH[f'{FZID}|cont'] = {}; PATH['CUR|cont'] = {}; PATH['E0|cont'] = {}
for s in L.SHIFTS:
    for c in PCELLS:
        S2 = signal(c, s)
        for cap in L.CAPS:
            key = f'{int(cap/1e4)}萬|+{s}'
            nav = L.sim(P, S2, UNIV(c), cap=FCAP[cap], fresh=True)[0]
            sg = L.seg_dd(nav); vdd = stlib.maxdd(nav, TB, DE); vv = cg(nav, 'valid')
            PATH[f'{c}|fresh'][key] = dict(valid=vv, valid_dd=vdd, y2022_2023=cg(nav, 'y2022_2023'), since2024=cg(nav, 'since2024'), seg={k: sg[k] for k in L.SEGV})
            if c == FZID:
                PATH[f'{c}|fresh_blk'][key] = dict(valid=cg(L.sim(P, S2, UA, cap=FCAP[cap], fresh=True, block=BLK)[0], 'valid'))
            if c in ('CUR', FZID, 'E0'):
                nav = L.sim(P, S2, UNIV(c), cap=cap)[0]
                PATH[f'{c}|cont'][key] = dict(since2019=cg(nav, 'since2019'), full=cg(nav, 'full'), train=cg(nav, 'train'), maxdd=stlib.maxdd(nav, D0, DE))
            del nav
        del S2; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
res['paths'] = PATH
keys = list(PATH['CUR|fresh'])
assert len(keys) == 20


def pair(a, b, f, sub=None):
    gg = (lambda d: d[f]) if sub is None else (lambda d: d[f][sub])
    d = np.array([gg(PATH[a][k]) - gg(PATH[b][k]) for k in keys]) * 100.0
    return dict(npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), median=med(d), min=float(d.min()), max=float(d.max()))


res['paths_median'] = {nm: {f: med([D[k][f] for k in keys]) for f in D[keys[0]] if f != 'seg'} for nm, D in PATH.items()}
pv = {}
for c in (L0ID, 'E0') + tuple(L.CELLS):
    pv[c] = dict(valid=pair(f'{c}|fresh', 'CUR|fresh', 'valid'), valid_dd=pair(f'{c}|fresh', 'CUR|fresh', 'valid_dd'),
                 y2022_2023=pair(f'{c}|fresh', 'CUR|fresh', 'y2022_2023'), since2024=pair(f'{c}|fresh', 'CUR|fresh', 'since2024'),
                 seg={sg: pair(f'{c}|fresh', 'CUR|fresh', 'seg', sg) for sg in L.SEGV})
res['pairs_vs_cur'] = pv
p = pv[FZID]
p['fresh_blk'] = pair(f'{FZID}|fresh_blk', 'CUR|fresh', 'valid')
p['cont_since2019'] = pair(f'{FZID}|cont', 'CUR|cont', 'since2019')
res['pairs_vs_surge'] = dict(valid=pair(f'{FZID}|fresh', 'E0|fresh', 'valid'), valid_dd=pair(f'{FZID}|fresh', 'E0|fresh', 'valid_dd'))
MC = L.MAIN_CANDIDATE
if MC != FZID:
    lgm = L.sim(P, signal(MC, 0), UA, cap=FCAP[1e6], fresh=True)[1]
    BLKM, _ = s2lib.block_from(lgm, 5)
    PATH[f'{MC}|fresh_blk'] = {}
    for s in L.SHIFTS:
        S2 = signal(MC, s)
        for cap in L.CAPS:
            PATH[f'{MC}|fresh_blk'][f'{int(cap/1e4)}萬|+{s}'] = dict(valid=cg(L.sim(P, S2, UA, cap=FCAP[cap], fresh=True, block=BLKM)[0], 'valid'))
    pm = pv[MC]; pm['fresh_blk'] = pair(f'{MC}|fresh_blk', 'CUR|fresh', 'valid')
    res['main_candidate_descriptive'] = dict(cell=MC, note='事前指定的主候選；非凍結格，只作描述', V1=bool(pm['valid']['npos'] >= 15), V2=bool(pm['valid']['median'] >= 2.0),
                                             V3=bool(pm['fresh_blk']['median'] > 0), V4=bool(all(pm['seg'][sg]['median'] >= -2.0 for sg in L.SEGV)))
else:
    res['main_candidate_descriptive'] = dict(cell=MC, note='主候選即凍結格' if MC == FZID else 'dry')
V = dict(V1=p['valid']['npos'] >= 15, V2=p['valid']['median'] >= 2.0, V3=p['fresh_blk']['median'] > 0, V4=all(p['seg'][sg]['median'] >= -2.0 for sg in L.SEGV))
V = {k: bool(x) for k, x in V.items()}
passed = bool(T0 and all(V.values()))
res['verdict'] = dict(frozen=FZID, main_candidate=MC, T0=T0, **V, n_pass_V=int(sum(V.values())), overall='通過' if passed else '不通過')
print('判定', json.dumps(res['verdict'], ensure_ascii=False), flush=True)

# ---- 機制（描述；不作判定、不計試驗）：池內五分位、前 10 名、FCF 正負；訓練／驗證分開
G = P.G
rows = L.signal_rows(P, RT, 0)
QS = {}
tstat = lambda sr: dict(mean_pct=float(sr.mean() * 100), t=float(sr.mean() / sr.std(ddof=1) * np.sqrt(len(sr))), n=int(len(sr)))
MSET = [(s_, p_, g_) for s_ in L.SIGNALS for p_ in L.POOLS for g_ in L.GATES] + [(s_, p_, 'RAW') for s_ in L.DESC_SIGNALS for p_ in L.POOLS]
REC = {x: [] for x in MSET}
SGNREC = {p_: [] for p_ in L.POOLS}
for (m, k), (_, kn) in zip(rows[:-1], rows[1:]):
    F = SB.feats(k)
    if DRY:                                                # 乾跑：訊號換成亂數（只測程式路徑，不看任何真實訊號分組的報酬）
        F = dict(F)
        for s_ in L.SIGNALS + L.DESC_SIGNALS:
            F[s_] = np.where(np.isfinite(F[s_]), np.random.default_rng(k + len(s_)).normal(size=P.N), np.nan)
    ret = G[kn] / G[k] - 1
    b50 = float(P.E50[kn] / P.E50[k] - 1)
    for (s_, p_, g_) in MSET:
        ok = L.pools(P, UA, F, k, s_, g_)[p_] & np.isfinite(ret)
        idx = np.flatnonzero(ok)
        if len(idx) < 50:
            continue
        sc = F[s_][idx]; r = ret[idx]
        q = pd.qcut(pd.Series(sc).rank(method='first'), 5, labels=False).to_numpy()
        t10 = np.argsort(-sc, kind='stable')[:10]
        REC[(s_, p_, g_)].append(dict(month=str(m), best=float(r[q == 4].mean()), worst=float(r[q == 0].mean()), all=float(r.mean()), top10=float(r[t10].mean()), b50=b50, n=int(len(idx))))
    for p_ in L.POOLS:
        ok = L.pools(P, UA, F, k, 'FCFY', 'RAW')[p_] & np.isfinite(ret)
        pos, neg = ok & (F['FCFY'] > 0), ok & (F['FCFY'] <= 0)
        if pos.sum() >= 20 and neg.sum() >= 20:
            SGNREC[p_].append(dict(month=str(m), pos=float(ret[pos].mean()), neg=float(ret[neg].mean()), n_pos=int(pos.sum()), n_neg=int(neg.sum())))
PER = lambda df: (('train', (df['month'] >= '2016-01') & (df['month'] <= '2021-11')), ('valid', df['month'] >= '2021-12'))
for x, recs in REC.items():
    df = pd.DataFrame(recs); o = {}
    if len(df):
        for per, msk in PER(df):
            z = df[msk]
            if len(z) < 3:
                continue
            for lab, a_, b_ in (('best_minus_worst', 'best', 'worst'), ('best_minus_all', 'best', 'all'), ('worst_minus_all', 'worst', 'all'),
                                ('top10_minus_all', 'top10', 'all'), ('top10_minus_0050', 'top10', 'b50'), ('all_minus_0050', 'all', 'b50')):
                o[f'{per}|{lab}'] = tstat(z[a_] - z[b_])
            o[f'{per}|n_pool_mean'] = float(z['n'].mean())
    QS['|'.join(x)] = o
SG = {}
for p_, recs in SGNREC.items():
    df = pd.DataFrame(recs); o = {}
    if len(df):
        for per, msk in PER(df):
            z = df[msk]
            if len(z) >= 3:
                o[f'{per}|pos_minus_neg'] = tstat(z['pos'] - z['neg']); o[f'{per}|neg_frac'] = float((z['n_neg'] / (z['n_neg'] + z['n_pos'])).mean())
    SG[p_] = o
res['quintiles'] = dict(note='每月訊號日收盤 → 下一訊號日收盤含息報酬（P.G），等權、不扣成本、位移 0。best＝訊號最高 1/5、worst＝最低 1/5、all＝該池全部、top10＝訊號最高 10 檔、b50＝0050 含息同期報酬。'
                             'CAPXY（資本支出低者優先）、EY（盈餘殖利率）只作描述。中途下市者無下一期價格而被排除（偏樂觀）。', table=QS,
                        fcf_sign=dict(note='FCFY > 0 的股票減 FCFY ≤ 0 的股票（同池、等權、月報酬）', table=SG))
print('機制完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

# ---- B-VOL（benchlib v1.5 judge；暫定）
sys.path.insert(0, str(L.AG.parent / 'benchmark'))
sys.path.insert(0, str(H0))
import benchlib as BL                                          # noqa: E402
nf = mainnav[f'{FZID}|cont']
sr = nf.pct_change().dropna()
try:
    j = BL.judge(sr, TA, TB, P.IDX[P.IDX > TB][0], DE, strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)
    jj = json.loads(BL.judge_json(j))
    (H / 'bvol_judge.json').write_text(json.dumps(jj, ensure_ascii=False, indent=1))
    vs = {}
    for lab, ev in jj['variants'].items():
        vs[lab] = {k: ev.get(k) for k in ('branch', 'beat', 'failed', 'sigma_star', 'p_raw', 'vol_ratio_bvol', 'vol_ratio_b0050')}
        for b in ('BVOL', 'B0050', 'BVOL_REF'):
            d = ev.get('detail', {}).get(b)
            if d:
                pk = lambda z: {k: z.get(k) for k in ('cagr', 'vol', 'sharpe', 'mdd_daily')}
                vs[lab][b] = dict(strategy=pk(d['strategy']), benchmark=pk(d['benchmark']), excess_ann_mean=d.get('excess_ann_mean'), excess_t_hac=d.get('excess_t_hac'),
                                  sharpe_ann_diff=d.get('sharpe_ann_diff'), lw_p_one=d.get('lw_p_one'), cond_sharpe=d.get('cond_sharpe'), cond_cagr=d.get('cond_cagr'), cond_mdd=d.get('cond_mdd'))
    res['bvol'] = dict(verdict=jj['verdict'], beat_provisional=jj['beat_provisional'], final=jj['final'], judge_core_sha256=jj['judge_core_sha256'],
                       strategy_sha256=jj['strategy_sha256'], variants=vs, file='bvol_judge.json')
except Exception as e:                                         # 記錄錯誤，不改判定
    res['bvol'] = dict(error=f'{type(e).__name__}: {e}')
print('B-VOL', json.dumps({k: v for k, v in res['bvol'].items() if k != 'variants'}, ensure_ascii=False, default=str)[:800], flush=True)
res['meta'].update(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(H / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame({k: v for k, v in mainnav.items()}).to_csv(H / 'main_navs.csv.gz')
print(json.dumps(dict(valid=p['valid'], dd=p['valid_dd'], blk=p['fresh_blk'], seg={k: x['median'] for k, x in p['seg'].items()},
                      vs_surge=res['pairs_vs_surge'], random=res['random_rank_control']['random_median']), ensure_ascii=False))
print(res['meta'])
