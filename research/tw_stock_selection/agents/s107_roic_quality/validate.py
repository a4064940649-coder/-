#!/usr/bin/env python3
"""S107 驗證期（只跑一次）：凍結格 vs 現行，重新起跑（只留營收月份 ≥ 2021-12 的進場訊號；起始資金按現行 2021-12-30 淨值縮放）× 20 條路徑，
驗證窗 2021-12-30 → 2026-10-22；S25 的 V1～V4；R2 現行線性縮放到同曝險（全期持股比例差 > 3 個百分點時為必要條件）；
另報被排除／被加入交易逐筆、成本加倍、逐年、全期連續（描述）、集中度與滾動一年 SR<0 比例。
results.json 已存在就拒絕重跑。用法：python3 -I -B validate.py [--dry0｜--dry]
  --dry0：凍結格換成現行（恆等），配對差應全為 0；不寫檔。
  --dry ：凍結格換成 Q1_ROIC_LOW3 走完全部程式路徑；不寫檔、不印任何數字。"""
import sys, json, time, resource, gc, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
DRY0 = '--dry0' in sys.argv
DRY = '--dry' in sys.argv or DRY0
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
PSHA = None
if not DRY:
    PSHA = sha(HERE / 'PREREG.json'); assert PSHA == (HERE / 'PREREG.sha256').read_text().split()[0]
    for ln in (HERE / 'code.sha256').read_text().splitlines():
        h, f = ln.split(); assert sha(HERE / f) == h, f'{f} 與登記時不同'
sys.path.insert(0, str(HERE))
import s107lib as L
from s107lib import stlib, s2lib
if DRY:
    FZ = dict(frozen_for_validation='Q1_ROIC_LOW3', selected='DRY', T0_pass=False)
else:
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次'
    assert sha(HERE / 'FROZEN.json') == (HERE / 'FROZEN.sha256').read_text().split()[0]
    FZ = json.loads((HERE / 'FROZEN.json').read_text()); assert FZ['PREREG_sha256'] == PSHA
FZC = FZ['frozen_for_validation']
t_all = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
FN = L.Fund(P)
S00 = L.signal(P, U, RT, 0)
allk = sorted(set(x['k'] + s for x in S00['info'] for s in L.SHIFTS if x['k'] + s < P.T))
IND, _ = L.industry_rows(P, allk)
FT = L.Feat(P, U, FN, IND)
del S00
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE, D19, TA, TB, T23 = P.IDX[P.t0], P.IDX[-1], lastb('2019-01-01'), lastb('2016-02-01'), lastb('2022-01-01'), lastb('2024-01-01')
WIN = dict(valid=(TB, DE), y2022_2023=(TB, T23), since2024=(T23, DE))
cg = lambda nav, k: stlib.cagr(nav, *WIN[k])
bench = pd.Series(P.E50, index=P.IDX)
sfm = lambda st, a=TB, b=DE: float(np.nanmean(st['stockfrac'].loc[a:b].to_numpy()))
NM = ('CUR', 'FZ')


def sig_of(S, nm):
    """回傳 (S', rec)。DRY0：凍結格＝恆等（dry=True）。"""
    if nm == 'CUR':
        return S, None
    return L.apply_cell(P, U, RT, S, FT, FZC, dry=DRY0)


def ex_0050(lg):
    return lg['ret'].to_numpy() - (bench.reindex(pd.DatetimeIndex(lg['exit_date'])).to_numpy() / bench.reindex(pd.DatetimeIndex(lg['ent_date'])).to_numpy() - 1)


def tstats(y, lst=False):
    if not len(y):
        return dict(n=0)
    ex = ex_0050(y)
    o = dict(n=int(len(y)), win=float((y['ret'] > 0).mean()), mean_ret=float(y['ret'].mean()), median_ret=float(y['ret'].median()), pnl_sum=float(y['pnl'].sum()),
             mean_ex_0050=float(np.nanmean(ex)), median_ex_0050=float(np.nanmedian(ex)))
    if lst:
        o['list'] = [dict(code=str(r.code), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), ex=float(e), why=str(r.why)) for r, e in zip(y.itertuples(), ex)]
    return o


res = dict(PREREG_sha256=PSHA, frozen=FZC, selected=FZ['selected'], T0_pass=bool(FZ['T0_pass']), e50_valid=stlib.cagr(bench, TB, DE))

# ---- 全期連續標準路徑：曝險（R2 觸發）、集中度、滾動一年 SR<0
S0 = L.signal(P, U, RT, 0)
SG0 = {}; REC0 = None
for nm in NM:
    SG0[nm], r = sig_of(S0, nm)
    if nm == 'FZ':
        REC0 = r
cont_std = {}
for nm in NM:
    nav, lg, st = L.sim(P, SG0[nm], U, cap=1e6)
    cont_std[nm] = dict(avg_stockfrac=sfm(st, D0, DE), since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE),
                        roll252_sr_neg=L.roll_sr_neg(nav), top5pct=L.top5_share(lg), n_all=int(len(lg)))
    if nm == 'CUR':
        ratio = float(nav.loc[TB] / 1e6)
    del nav, lg, st
FCAP = {cap: cap / ratio for cap in L.CAPS}
res['cont_std_2015'] = cont_std; res['ratio_nav_TB'] = ratio

# ---- 重新起跑主跑（100 萬縮放、位移 0）
F0 = {nm: L.fresh_from(SG0[nm]) for nm in NM}
MAIN = {}; LG = {}
for nm in NM:
    nav, lg, st = L.sim(P, F0[nm], U, cap=FCAP[1e6])
    assert (lg['ent_date'] >= pd.Timestamp('2022-01-01')).all()
    cl = lg[lg['why'] != 'open_end']
    top5 = cl.sort_values('pnl', ascending=False).head(5)
    o = dict(cagr={k: cg(nav, k) for k in WIN}, maxdd=stlib.maxdd(nav, TB, DE), seg=L.seg_dd(nav), n_closed=int(len(cl)), n_all=int(len(lg)), trades=tstats(cl),
             avg_stockfrac=sfm(st), final_nav=float(nav.iloc[-1]), top5_pnl_share=float(top5['pnl'].sum() / cl['pnl'].sum()), top5=[str(c) for c in top5['code']],
             top5pct=L.top5_share(lg), roll252_sr_neg_valid=L.roll_sr_neg(nav.loc[TB:DE]), noslot=int(st['noslot']), blk_limup=int(st['blk_limup']))
    o['costx2_valid'] = cg(L.sim(P, F0[nm], U, cap=FCAP[1e6], cost='strict_x2')[0], 'valid')
    MAIN[nm] = o; LG[nm] = (nav, lg)
# 被排除／被加入（驗證窗訊號）
rv = [r for r in REC0 if r['k'] > P.IDX.get_loc(TB) - 1 and P.IDX[r['k']] > TB]
rm, ad = L.rec_sets(rv)
lc, lf = LG['CUR'][1], LG['FZ'][1]
isrm = np.array([(int(j), int(k)) in rm for j, k in zip(lc['j'], lc['sig_t'])], bool)
isad = np.array([(int(j), int(k)) in ad for j, k in zip(lf['j'], lf['sig_t'])], bool)
res['excluded_trades_valid'] = dict(n_removed_names=len(rm), n_added_names=len(ad), removed_trades_in_current=tstats(lc[isrm], lst=True),
                                    kept_trades_in_current=tstats(lc[~isrm]), added_trades_in_frozen=tstats(lf[isad], lst=True))
yr = lambda nav: {int(y): float(v) for y, v in (nav.loc[TB:DE].groupby(nav.loc[TB:DE].index.year).last().pct_change().dropna()).items()}
res['yearly_valid'] = dict(e0050=yr(bench), **{nm: yr(LG[nm][0]) for nm in NM})
if not DRY:
    df = pd.DataFrame({nm: LG[nm][0].loc[TB:] for nm in NM}); df['0050'] = bench.loc[TB:] / bench.loc[TB] * FCAP[1e6]
    df.round(2).to_csv(HERE / 'nav_valid_frozen_vs_current.csv.gz')
    LG['FZ'][1].drop(columns=['j']).round(6).to_csv(HERE / 'valid_trades_frozen.csv.gz', index=False)
# ---- V3 禁買聯集
b = {j: list(v) for j, v in s2lib.block_from(LG['CUR'][1], 5)[0].items()}
for j, v in s2lib.block_from(LG['FZ'][1], 5)[0].items():
    b.setdefault(j, []).extend(v)
BLK = b
res['V3_block_union'] = {str(P.COLS[j]): [[str(P.IDX[a].date()), str(P.IDX[c].date())] for a, c in v] for j, v in BLK.items()}
del LG, SG0, F0, S0; gc.collect()

# ---- 20 條路徑
PATH = {}
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    SG = {nm: sig_of(S, nm)[0] for nm in NM}
    FX = {nm: L.fresh_from(SG[nm]) for nm in NM}
    for cap in L.CAPS:
        key = f'{int(cap/1e4)}萬|+{s}'
        navs = {}
        for nm in NM:
            nav, lg, st = L.sim(P, FX[nm], U, cap=FCAP[cap])
            PATH.setdefault(f'{nm}|fresh', {})[key] = dict(valid=cg(nav, 'valid'), valid_dd=stlib.maxdd(nav, TB, DE), y2022_2023=cg(nav, 'y2022_2023'), since2024=cg(nav, 'since2024'),
                                                           seg=L.seg_dd(nav), avg_stockfrac=sfm(st), n_pos=int(len(lg)), roll252_sr_neg=L.roll_sr_neg(nav.loc[TB:DE]),
                                                           top5_share=L.top5_share(lg)['share_of_trade_pnl'])
            navs[nm] = nav; del lg, st
            PATH.setdefault(f'{nm}|blk', {})[key] = dict(valid=cg(L.sim(P, FX[nm], U, cap=FCAP[cap], block=BLK)[0], 'valid'))
            nav, lg, st = L.sim(P, SG[nm], U, cap=cap)
            PATH.setdefault(f'{nm}|cont', {})[key] = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), train=stlib.cagr(nav, TA, TB),
                                                          avg_stockfrac=sfm(st, D0, DE), roll252_sr_neg=L.roll_sr_neg(nav), top5_share=L.top5_share(lg)['share_of_trade_pnl']); del nav, lg, st
        lam = PATH['FZ|fresh'][key]['avg_stockfrac'] / PATH['CUR|fresh'][key]['avg_stockfrac']
        sc = L.scaled_current(navs['CUR'], bench, lam, TB, DE)
        PATH.setdefault('SCALED|fresh', {})[key] = dict(valid=stlib.cagr(sc, TB, DE), valid_dd=stlib.maxdd(sc, TB, DE), lam=float(lam)); del sc, navs
    del S, SG, FX; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
res['paths'] = PATH
keys = list(PATH['CUR|fresh'])


def pair(a, b, f, sub=None):
    ga = np.array([PATH[a][k][f][sub] if sub else PATH[a][k][f] for k in keys]); gb = np.array([PATH[b][k][f][sub] if sub else PATH[b][k][f] for k in keys])
    d = (ga - gb) * 100
    return dict(median=float(np.nanmedian(d)), npos=int((d > 0).sum()), min=float(np.nanmin(d)), max=float(np.nanmax(d)), a_median=float(np.nanmedian(ga)), b_median=float(np.nanmedian(gb)))


expo = dict(current=cont_std['CUR']['avg_stockfrac'], frozen=cont_std['FZ']['avg_stockfrac']); expo['diff_pp'] = (expo['frozen'] - expo['current']) * 100
trig = bool(abs(expo['diff_pp']) > 3.0)
pv = dict(valid=pair('FZ|fresh', 'CUR|fresh', 'valid'), valid_dd=pair('FZ|fresh', 'CUR|fresh', 'valid_dd'), y2022_2023=pair('FZ|fresh', 'CUR|fresh', 'y2022_2023'),
          since2024=pair('FZ|fresh', 'CUR|fresh', 'since2024'), seg={sg: pair('FZ|fresh', 'CUR|fresh', 'seg', sg) for sg in L.SEGV},
          blk=pair('FZ|blk', 'CUR|blk', 'valid'), stockfrac=pair('FZ|fresh', 'CUR|fresh', 'avg_stockfrac'),
          roll252_sr_neg_valid=pair('FZ|fresh', 'CUR|fresh', 'roll252_sr_neg'), top5_share_valid=pair('FZ|fresh', 'CUR|fresh', 'top5_share'),
          R2_vs_scaled=pair('FZ|fresh', 'SCALED|fresh', 'valid'), scaled_vs_current=pair('SCALED|fresh', 'CUR|fresh', 'valid'),
          cont={f: pair('FZ|cont', 'CUR|cont', f) for f in ('since2019', 'full', 'maxdd', 'train', 'avg_stockfrac', 'roll252_sr_neg', 'top5_share')})
V = dict(V1=pv['valid']['npos'] >= 15, V2=pv['valid']['median'] >= 2.0, V3=pv['blk']['median'] > 0, V4=all(pv['seg'][sg]['median'] >= -2.0 for sg in L.SEGV))
V = {k: bool(v) for k, v in V.items()}
R2raw = bool(pv['R2_vs_scaled']['median'] > 0 and pv['R2_vs_scaled']['npos'] >= 15)
R2 = bool(R2raw or not trig)
sel = FZ['selected']; T0 = bool(FZ['T0_pass'])
s25 = bool(sel not in ('不改', 'DRY') and sel == FZC and T0 and all(V.values()))
passed = bool(s25 and R2)
res.update(main=MAIN, exposure_full_period_std=expo, R2_triggered=trig, pairs=pv,
           verdict=dict(**V, S25_pass=s25, R2_triggered=trig, R2_beats_scaled_current=R2raw, R2=R2, n_pass_V=int(sum(V.values())), overall='通過（僅為候選）' if passed else '不通過'))
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), dry=DRY)
if DRY0:
    assert all(pv[k]['min'] == 0 and pv[k]['max'] == 0 for k in ('valid', 'valid_dd', 'blk')), {k: pv[k] for k in ('valid', 'valid_dd', 'blk')}
    assert abs(np.median([PATH['CUR|cont'][k]['since2019'] for k in keys]) - L.TARGET['paths_median']) < 1e-12
    print('DRY0 OK', res['meta'])
elif DRY:
    json.dumps(res, ensure_ascii=False, default=str); print('DRY OK（未印任何數字、未寫檔）', res['meta'])
else:
    (HERE / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    print('判定', json.dumps(res['verdict'], ensure_ascii=False))
    print(json.dumps(pv, ensure_ascii=False)); print(json.dumps(res['cont_std_2015'], ensure_ascii=False))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != 'list'} for k, v in res['excluded_trades_valid'].items() if isinstance(v, dict)}, ensure_ascii=False))
    print(res['meta'])
