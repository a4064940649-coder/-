#!/usr/bin/env python3
"""S142 驗證期（凍結後只跑一次）：兩個家族的凍結格各自對自己的 CUR，判定 T0（取自 FROZEN.txt）＋V1～V4（同 S25）。
判定用：重新起跑（買進家族只保留 2021-12-30 收盤起的事件買進；避開家族只保留營收月份 ≥ 2021-12 的 SURGE 訊號；起始資金縮放使 2021-12-30 淨值＝名目資金）
× 20 條路徑，驗證窗 2021-12-30 → 2026-10-22。
描述（PREREG 第九節，不作判定）：B-VOL（benchlib v1.5 judge，暫定）；與 SURGE 的相關、兩段空頭、各半組合；其餘格 20 條路徑；
  隨機對照（買進：同日同檔數、上市池內隨機股；避開：同月同檔數隨機剔除）各 20 次（seed 142）；成本加倍；逐年；事件研究（不扣成本）。
results.json 已存在就拒絕重跑。python3 -I -B validate.py [--dry]（乾跑：事件格一律換成 SURGE，事件研究只跑 2016 年，輸出到 scratchpad）"""
import sys, json, hashlib, time, resource, gc, re
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s142lib as L
from s142lib import s10lib, s2lib, stlib, B

H0 = Path(__file__).resolve().parent
H = H0
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
DRY = '--dry' in sys.argv
if not DRY:
    for n in ('PREREG', 'FROZEN'):
        assert sha(H / f'{n}.txt') == (H / f'{n}.sha256').read_text().split()[0], f'{n}.txt 與 sha256 不符'
    for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', (H / 'PREREG.txt').read_text()):
        assert sha((H / n).resolve()) == v, f'{n} 在登記後被改過'
    assert not (H / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次，拒絕重跑'
    FZT = (H / 'FROZEN.txt').read_text()
    FZ = {f: re.search(rf'FROZEN_{f} (\S+)', FZT).group(1) for f in ('BUY', 'AVOID')}
    T0 = {f: re.search(rf'T0_{f} (\S+)', FZT).group(1) == 'True' for f in ('BUY', 'AVOID')}
else:
    FZ = dict(BUY='ENT_H20', AVOID='SKIP_ON'); T0 = dict(BUY=False, AVOID=False)
    H = L.SCR / 'dry'; H.mkdir(parents=True, exist_ok=True)
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = B.load()
EV = L.Events(P)
print('載入完成', FZ, T0, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE = P.IDX[P.t0], P.IDX[-1]
TA, TB, D19, D24 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01'), lastb('2024-01-01')
TBi = int(np.searchsorted(P.IDX.values, np.datetime64(TB)))
WIN = {'valid': (TB, DE), 'y2022_2023': (TB, D24), 'since2024': (D24, DE), 'since2019': (D19, DE), 'full': (D0, DE), 'train': (TA, TB)}
cg = lambda nav, k: stlib.cagr(nav, *WIN[k])
med = lambda v: float(np.median(v))
bench = pd.Series(P.E50[P.t0:], index=P.IDX[P.t0:])
BASE = {'BUY': 'CUR_B', 'AVOID': 'CUR_A'}
S0c = {}


def e0(s):
    if s not in S0c:
        S0c.clear(); S0c[s] = s10lib.make_signal_s10(P, UT, RT, shift=s)
    return S0c[s]


def signal(c, s, rng=None):
    if c == 'CUR_B':
        return L.cur_signal(P, RT, s), UT
    if c == 'CUR_A' or (DRY and c in L.CELLS):               # 乾跑：事件格一律換成 SURGE（已公開），只測程式路徑
        return e0(s), UT
    if c in L.BUY:
        S = L.buy_signal(P, UT, RT, EV, c, s)
        if rng is not None:                                   # 隨機對照：同一天同檔數，改抽池內其他股票
            sig = np.zeros_like(S['sig']); rank = np.full(S['rank'].shape, np.nan)
            for k in np.flatnonzero(S['sig'].any(axis=1)):
                n = int(S['sig'][k].sum()); pool = np.flatnonzero(UT[k])
                if len(pool):
                    pick = rng.choice(pool, size=min(n, len(pool)), replace=False); sig[k, pick] = True; rank[k, pick] = rng.random(len(pick))
            S['sig'] = sig; S['rank'] = rank
        return S, UT
    S = L.avoid_signal(P, UT, RT, EV, c, s, S0=e0(s))
    if rng is not None and L.AVOID[c][1] == 'skip':           # 隨機對照：每月剔除同檔數、對象隨機
        S0 = e0(s); sig = S0['sig'].copy(); rank = S0['rank'].copy()
        for r in S['rec']:
            if r['removed']:
                tg = np.flatnonzero(S0['sig'][r['k']]); rm = rng.choice(tg, size=len(r['removed']), replace=False)
                sig[r['k'], rm] = False; rank[r['k'], rm] = np.nan
        S['sig'] = sig; S['rank'] = rank
    return S, UT


FCAP = None
res = dict(dry=DRY, frozen=FZ, T0=T0, meta=dict(valid_from=str(TB.date()), end=str(DE.date())),
           bench_0050_index={k: dict(cagr=cg(bench, k), maxdd=stlib.maxdd(bench, *WIN[k])) for k in WIN}, main={}, families={})
if not DRY:
    res.update(PREREG_sha256=(H / 'PREREG.sha256').read_text().split()[0], FROZEN_sha256=(H / 'FROZEN.sha256').read_text().split()[0])
Sc, Uc = signal('CUR_B', 0)
ratio = float(L.sim(P, Sc, Uc, cap=1e6, TBi=TBi)[0].loc[TB] / 1e6)
FCAP = {cap: cap / ratio for cap in L.CAPS}
res['meta']['fresh_capital_scale'] = ratio

# ---- 主跑（位移 0、100 萬）
MAINC = ('CUR_B', 'CUR_A', FZ['BUY'], FZ['AVOID'])
mainlg, mainnav = {}, {}
for mode in ('fresh', 'cont'):
    fr = mode == 'fresh'
    for c in MAINC:
        S, U = signal(c, 0)
        cap = FCAP[1e6] if fr else 1e6; b0 = TB if fr else D0
        nav, lg, st = L.sim(P, S, U, cap=cap, TBi=TBi if fr else None)
        if len(lg):
            lg['code'] = lg['code'].astype(str)
        x = lg[lg['ent_date'] > TB] if (fr and len(lg)) else lg
        mainlg[f'{c}|{mode}'] = x; mainnav[f'{c}|{mode}'] = nav
        ks = ('valid', 'y2022_2023', 'since2024') if fr else tuple(WIN)
        R = dict(cagr={k: cg(nav, k) for k in ks}, maxdd=stlib.maxdd(nav, b0, DE), seg=B.seg_dd(nav), sharpe=stlib.sharpe(nav, b0, DE), n_all=int(len(x)),
                 avg_stockfrac=float(np.nanmean(st['stockfrac'].loc[b0:].to_numpy())), avg_npos=float(st['avg_npos']), yearly=stlib.yearly(nav.loc[b0:], bench))
        if len(x):
            xc = x[x['why'] != 'open_end']
            R['trades'] = dict(n_closed=int(len(xc)), win=float((xc['ret'] > 0).mean()), mean=float(xc['ret'].mean()), median=float(xc['ret'].median()),
                               hold_days_mean=float(xc['hold_days'].mean()), tpex_frac=float((xc['market'] == 'tpex').mean()), top5_share=B.top5_share(x, nav.loc[b0:], float(nav.loc[b0])))
        if c in (FZ['BUY'], FZ['AVOID']):
            R['costx2'] = {k: cg(L.sim(P, S, U, cap=cap, cost='strict_x2', TBi=TBi if fr else None)[0], k) for k in ks}
        res['main'][f'{c}|{mode}'] = R
        del st, S
    gc.collect()
assert abs(res['main']['CUR_A|cont']['cagr']['since2019'] - L.TARGET['since2019']) < 1e-9, 'SURGE 主跑與正式數字不符'
print('主跑完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

# ---- V3 禁買
BLK = {}
for fam in ('BUY', 'AVOID'):
    u = {}
    srcs = [FZ[fam]] + (['CUR_A'] if fam == 'AVOID' else [])
    tops = []
    for c in srcs:
        b, t5 = s2lib.block_from(mainlg[f'{c}|fresh'], 5)
        for j, v in b.items():
            u.setdefault(j, []).extend(v)
        tops += [dict(src=c, code=str(r.code), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), pnl=float(r.pnl)) for r in t5.itertuples()]
    BLK[fam] = u; res['families'][fam] = dict(V3_block=tops)
for fam in ('BUY', 'AVOID'):
    x = mainlg[f'{FZ[fam]}|fresh']
    res['families'][fam]['top10'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), ret=float(r.ret), pnl=float(r.pnl)) for r in x.sort_values('pnl', ascending=False).head(10).itertuples()]
    res['families'][fam]['bottom10'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), ret=float(r.ret), pnl=float(r.pnl)) for r in x.sort_values('pnl').head(10).itertuples()]


# ---- 與 SURGE 相關
def corr_block(nf, ne, nc, a, b):
    r = nf.loc[a:b].pct_change().dropna(); re_ = ne.loc[a:b].pct_change().dropna(); rc = nc.loc[a:b].pct_change().dropna()
    mo = lambda n: n.loc[a:b].resample('ME').last().pct_change().dropna()
    o = dict(daily=float(r.corr(re_)), monthly=float(mo(nf).corr(mo(ne))), daily_excess_vs_0050=float((r - rc).corr(re_ - rc)),
             monthly_excess_vs_0050=float((mo(nf) - mo(nc)).corr(mo(ne) - mo(nc))))
    for nm, w in (('half_frozen_surge', (r + re_) / 2), ('half_0050_surge', (rc + re_) / 2), ('frozen', r), ('surge', re_), ('cur_0050', rc)):
        nv = (1 + w).cumprod()
        o[nm] = dict(cagr=stlib.cagr(nv), maxdd=stlib.maxdd(nv), sharpe=float(w.mean() / w.std() * np.sqrt(252)))
    return o


for fam in ('BUY', 'AVOID'):
    f = FZ[fam]
    res['families'][fam]['surge_corr'] = dict(valid_fresh=corr_block(mainnav[f'{f}|fresh'], mainnav['CUR_A|fresh'], mainnav['CUR_B|fresh'], TB, DE),
                                              train_cont=corr_block(mainnav[f'{f}|cont'], mainnav['CUR_A|cont'], mainnav['CUR_B|cont'], TA, TB))
    seg = {}
    for sg in L.SEGV:
        a, b = L.SEGMENTS[sg]
        seg[sg] = {c: dict(ret=float(mainnav[f'{c}|fresh'].loc[a:b].iloc[-1] / mainnav[f'{c}|fresh'].loc[:a].iloc[-1] - 1), dd=B.seg_dd(mainnav[f'{c}|fresh'])[sg])
                   for c in ('CUR_B', 'CUR_A', f)}
    res['families'][fam]['bear_segments_fresh'] = seg
del mainlg

# ---- 隨機對照
rng = np.random.default_rng(142)
for fam in ('BUY', 'AVOID'):
    f = FZ[fam]
    if fam == 'AVOID' and L.AVOID[f][1] != 'skip':
        res['families'][fam]['random_control'] = dict(note='凍結格是「持有中遇事件就賣」，沒有對應的隨機剔除對照（PREREG 第九節）')
        continue
    draws = []
    for _ in range(20):
        S, U = signal(f, 0, rng=rng)
        draws.append(cg(L.sim(P, S, U, cap=FCAP[1e6], TBi=TBi)[0], 'valid')); del S
    v = res['main'][f'{f}|fresh']['cagr']['valid']
    res['families'][fam]['random_control'] = dict(frozen_valid=v, random_median=med(draws), random_min=float(min(draws)), random_max=float(max(draws)),
                                                  n_random_below_frozen=int(sum(d < v for d in draws)), draws=draws)
print('隨機對照完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

# ---- 20 條路徑
PC = ('CUR_B', 'CUR_A') + L.CELLS
PATH = {f'{c}|fresh': {} for c in PC}
for fam in ('BUY', 'AVOID'):
    PATH[f'{FZ[fam]}|fresh_blk'] = {}; PATH[f'{BASE[fam]}|fresh_blk'] = {}
for s in L.SHIFTS:
    for c in PC:
        S, U = signal(c, s)
        for cap in L.CAPS:
            key = f'{int(cap/1e4)}萬|+{s}'
            nav = L.sim(P, S, U, cap=FCAP[cap], TBi=TBi)[0]
            sg = B.seg_dd(nav)
            PATH[f'{c}|fresh'][key] = dict(valid=cg(nav, 'valid'), valid_dd=stlib.maxdd(nav, TB, DE), y2022_2023=cg(nav, 'y2022_2023'), since2024=cg(nav, 'since2024'),
                                           seg={k: sg[k] for k in L.SEGV})
            for fam in ('BUY', 'AVOID'):
                if c in (FZ[fam], BASE[fam]):
                    PATH[f'{c}|fresh_blk'][key] = dict(valid=cg(L.sim(P, S, U, cap=FCAP[cap], TBi=TBi, block=BLK[fam])[0], 'valid'))
            del nav
        del S; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
res['paths'] = PATH
keys = list(PATH['CUR_B|fresh'])
assert len(keys) == 20


def pair(a, b, f, sub=None):
    gg = (lambda d: d[f]) if sub is None else (lambda d: d[f][sub])
    d = np.array([gg(PATH[a][k]) - gg(PATH[b][k]) for k in keys]) * 100.0
    return dict(npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), median=med(d), min=float(d.min()), max=float(d.max()))


res['paths_median'] = {nm: {f: med([D[k][f] for k in keys]) for f in D[keys[0]] if f != 'seg'} for nm, D in PATH.items()}
res['pairs'] = {c: dict(base=('CUR_B' if c in L.BUY else 'CUR_A'), valid=pair(f'{c}|fresh', 'CUR_B|fresh' if c in L.BUY else 'CUR_A|fresh', 'valid'),
                        valid_dd=pair(f'{c}|fresh', 'CUR_B|fresh' if c in L.BUY else 'CUR_A|fresh', 'valid_dd'),
                        vs_0050=pair(f'{c}|fresh', 'CUR_B|fresh', 'valid'), vs_surge=pair(f'{c}|fresh', 'CUR_A|fresh', 'valid'),
                        seg={sg: pair(f'{c}|fresh', 'CUR_B|fresh' if c in L.BUY else 'CUR_A|fresh', 'seg', sg) for sg in L.SEGV}) for c in L.CELLS}
for fam in ('BUY', 'AVOID'):
    f = FZ[fam]; p = res['pairs'][f]
    blk = pair(f'{f}|fresh_blk', f'{BASE[fam]}|fresh_blk', 'valid')
    V = dict(V1=p['valid']['npos'] >= 15, V2=p['valid']['median'] >= 2.0, V3=blk['median'] > 0, V4=all(p['seg'][sg]['median'] >= -2.0 for sg in L.SEGV))
    V = {k: bool(x) for k, x in V.items()}
    res['families'][fam]['verdict'] = dict(frozen=f, base=BASE[fam], T0=T0[fam], **V, V3_pair=blk, overall='通過' if (T0[fam] and all(V.values())) else '不通過')
    print('判定', fam, json.dumps(res['families'][fam]['verdict'], ensure_ascii=False), flush=True)

# ---- 事件研究（描述，不扣成本）：a 日開盤買 → a+H−1 日收盤，減同窗 0050
O, C, G = P.O, P.CF, P.G
es = {}
for nm, (ev, delay, cond) in (('ENT', ('ENT', 0, 'all')), ('ENT_D5', ('ENT', 5, 'all')), ('DN_D5', ('ENT', 5, 'drop')), ('ENTSEC', ('ENT', 0, 'sec')),
                              ('RST', ('RST', 0, 'all'))):
    x = EV.select(ev, 'drop' if cond == 'drop' else 'all')
    if cond == 'sec':
        x = x[x['sec']]
    a = x['a'].to_numpy() + delay; j = x['j'].to_numpy()
    ok = (a + 20 < P.T) & (a >= 21)
    a, j = a[ok], j[ok]
    ok = UT[a - 1, j]
    a, j = a[ok], j[ok]
    per = np.where(P.IDX[a] <= TB, 'train', 'valid')
    if DRY:
        m = P.IDX[a] < pd.Timestamp('2017-01-01'); a, j, per = a[m], j[m], per[m]
    o = {}
    with np.errstate(invalid='ignore', divide='ignore'):
        pre = G[a - 1 - delay, j] / G[a - 21 - delay, j] - 1          # 公告日 d 收盤前 20 日報酬（事件定義描述）
    for pp in ('train', 'valid'):
        z = pre[(per == pp) & np.isfinite(pre)]
        if len(z) > 2:
            o[f'{pp}|pre20'] = dict(n=int(len(z)), mean_pct=float(z.mean() * 100), median_pct=float(np.median(z) * 100))
    for Hh in (1, 5, 10, 20):
        with np.errstate(invalid='ignore', divide='ignore'):
            r = C[a, j] / O[a, j] * G[a + Hh - 1, j] / G[a, j] - 1
            rb = P.E50[a + Hh - 1] / P.E50O[a] - 1
        ex = r - rb
        for pp in ('train', 'valid'):
            z = ex[(per == pp) & np.isfinite(ex)]
            if len(z) > 2:
                o[f'{pp}|H{Hh}'] = dict(n=int(len(z)), mean_pct=float(z.mean() * 100), median_pct=float(np.median(z) * 100), t=float(z.mean() / z.std(ddof=1) * np.sqrt(len(z))),
                                        win=float((z > 0).mean()))
    es[nm] = o
res['event_study'] = dict(note='上市池內事件；買進列開盤買、a+H−1 日收盤，含息，減同窗 0050（開盤→收盤），不扣成本（來回嚴成本約 1.0%～1.2%）；同一事件日多檔視為獨立（t 偏高）', table=es)

# ---- B-VOL
sys.path.insert(0, str(L.AG.parent / 'benchmark'))
import benchlib as BL                                          # noqa: E402
for fam in ('BUY', 'AVOID'):
    sr = mainnav[f'{FZ[fam]}|cont'].pct_change().dropna()
    try:
        j = json.loads(BL.judge_json(BL.judge(sr, TA, TB, P.IDX[TBi + 1], DE, strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)))
        (H / f'bvol_judge_{fam}.json').write_text(json.dumps(j, ensure_ascii=False, indent=1))
        vs = {}
        for lab, ev in j['variants'].items():
            vs[lab] = {k: ev.get(k) for k in ('branch', 'beat', 'failed', 'sigma_star', 'p_raw', 'vol_ratio_bvol')}
            for b in ('BVOL', 'B0050'):
                d = ev.get('detail', {}).get(b)
                if d:
                    pk = lambda z: {k: z.get(k) for k in ('cagr', 'vol', 'sharpe', 'mdd_daily')}
                    vs[lab][b] = dict(strategy=pk(d['strategy']), benchmark=pk(d['benchmark']), excess_ann_mean=d.get('excess_ann_mean'), excess_t_hac=d.get('excess_t_hac'),
                                      sharpe_ann_diff=d.get('sharpe_ann_diff'), lw_p_one=d.get('lw_p_one'))
        res['families'][fam]['bvol'] = dict(verdict=j['verdict'], beat_provisional=j['beat_provisional'], judge_core_sha256=j['judge_core_sha256'],
                                            strategy_sha256=j['strategy_sha256'], variants=vs)
    except Exception as e:
        res['families'][fam]['bvol'] = dict(error=f'{type(e).__name__}: {e}')
    print('B-VOL', fam, str(res['families'][fam]['bvol'].get('verdict', res['families'][fam]['bvol']))[:200], flush=True)
res['meta'].update(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(H / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame(mainnav).to_csv(H / 'main_navs.csv.gz')
print(res['meta'])
