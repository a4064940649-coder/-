#!/usr/bin/env python3
"""S110 驗證期（只跑一次）：凍結格 vs 現行，重新起跑（訊號日 2022-01 起；起始資金按現行 2021-12-30 淨值縮放）× 20 條路徑，
驗證窗 2021-12-30 → 2026-10-22；S25 的 V1～V4；R2 現行線性縮放到同曝險（觸發時為必要條件）；另報被放寬續抱的部位、成本加倍、逐年、全期連續（描述）、
集中度、平均持有期數、最大回撤。results.json 已存在就拒絕重跑。用法：python3 -I -B validate.py [--dry0｜--dry]
  --dry0：凍結格換成現行（CUR），只檢查流程，配對差應全為 0；不寫檔。
  --dry ：凍結格換成 G1 走完全部程式路徑；不寫檔、不印任何數字。"""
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
        h, f = ln.split()
        assert sha(HERE / f) == h, f'{f} 與登記時不同'
sys.path.insert(0, str(HERE))
import s110lib as L
from s110lib import stlib, s2lib
if DRY:
    FZ = dict(frozen_for_validation=('CUR' if DRY0 else 'G1'), selected='DRY', T0_pass=False)
else:
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次'
    assert sha(HERE / 'FROZEN.json') == (HERE / 'FROZEN.sha256').read_text().split()[0]
    FZ = json.loads((HERE / 'FROZEN.json').read_text()); assert FZ['PREREG_sha256'] == PSHA
t_all = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE, D19, TA, TB, T23 = P.IDX[P.t0], P.IDX[-1], lastb('2019-01-01'), lastb('2016-02-01'), lastb('2022-01-01'), lastb('2024-01-01')
WIN = dict(valid=(TB, DE), y2022_2023=(TB, T23), since2024=(T23, DE))
cg = lambda nav, k: stlib.cagr(nav, *WIN[k])
bench = pd.Series(P.E50, index=P.IDX)
sfm = lambda st, a=TB, b=DE: float(np.nanmean(st['stockfrac'].loc[a:b].to_numpy()))
FZC = FZ['frozen_for_validation']
NM = ['CUR', 'FZ']
CELL = dict(CUR='CUR', FZ=FZC)


def tstats(y):
    return dict(n=int(len(y)), win=float((y['ret'] > 0).mean()) if len(y) else None, mean_ret=float(y['ret'].mean()) if len(y) else None, median_ret=float(y['ret'].median()) if len(y) else None,
                pnl_sum=float(y['pnl'].sum()), cost_sum=float(y['cost'].sum()), pnl_per_cost=float(y['pnl'].sum() / y['cost'].sum()) if len(y) and y['cost'].sum() > 0 else None)


res = dict(PREREG_sha256=PSHA, frozen=FZC, selected=FZ['selected'], T0_pass=bool(FZ['T0_pass']), e50_valid=stlib.cagr(bench, TB, DE))

# ---- 全期連續標準路徑：曝險（R2 觸發）、集中度、滾動一年 SR<0、持有期數
SG0 = L.signal(P, U, RT, 0)
cont_std = {}
for nm in NM:
    nav, lg, st = L.sim(P, SG0, U, cap=1e6, cell=CELL[nm])
    cont_std[nm] = dict(avg_stockfrac=sfm(st, D0, DE), since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE),
                        roll252_sr_neg=L.roll_sr_neg(nav), top5pct=L.top5_share(lg), hold_periods=L.hold_periods(lg, SG0['sigrows']),
                        wr_saved=int(st.get('wr_saved', 0)), wr_extra_exit=int(st.get('wr_extra_exit', 0)))
    if nm == 'CUR':
        ratio = float(nav.loc[TB] / 1e6)
    del nav, lg, st
FCAP = {cap: cap / ratio for cap in L.CAPS}
res['cont_std_2015'] = cont_std; res['ratio_nav_TB'] = ratio

# ---- 重新起跑主跑（100 萬縮放、位移 0）
F0 = L.fresh_from(SG0)
MAIN = {}; LG = {}
for nm in NM:
    nav, lg, st = L.sim(P, F0, U, cap=FCAP[1e6], cell=CELL[nm])
    assert (lg['ent_date'] >= pd.Timestamp('2022-01-01')).all()
    cl = lg[lg['why'] != 'open_end']
    top5 = cl.sort_values('pnl', ascending=False).head(5)
    o = dict(cagr={k: cg(nav, k) for k in WIN}, maxdd=stlib.maxdd(nav, TB, DE), seg=L.seg_dd(nav), n_closed=int(len(cl)), n_all=int(len(lg)), trades=tstats(cl),
             avg_stockfrac=sfm(st), final_nav=float(nav.iloc[-1]), top5_pnl_share=float(top5['pnl'].sum() / cl['pnl'].sum()), top5=[str(c) for c in top5['code']],
             top5pct=L.top5_share(lg), hold_periods=L.hold_periods(lg, F0['sigrows']), roll252_sr_neg_valid=L.roll_sr_neg(nav.loc[TB:DE]), noslot=int(st['noslot']),
             blk_limup=int(st['blk_limup']), blk_min=int(st['blk_min']), blk_lot=int(st['blk_lot']))
    if CELL[nm] != 'CUR':
        o['wr_counts'] = dict(wr_checks=int(st['wr_checks']), wr_saved=int(st['wr_saved']), wr_extra_exit=int(st['wr_extra_exit']))
    o['costx2_valid'] = cg(L.sim(P, F0, U, cap=FCAP[1e6], cost='strict_x2', cell=CELL[nm])[0], 'valid')
    MAIN[nm] = o; LG[nm] = (nav, lg)
# 逐筆比較：凍結格與現行同一進場（j, ent_t）的部位，持有更久者（被放寬續抱）
a = LG['CUR'][1].set_index(['j', 'ent_t']); b = LG['FZ'][1].set_index(['j', 'ent_t'])
com = a.index.intersection(b.index)
diff = pd.DataFrame({'code': a.loc[com, 'code'], 'ret_cur': a.loc[com, 'ret'], 'ret_fz': b.loc[com, 'ret'], 'exit_cur': a.loc[com, 'exit_date'], 'exit_fz': b.loc[com, 'exit_date'],
                     'pnl_cur': a.loc[com, 'pnl'], 'pnl_fz': b.loc[com, 'pnl']})
ext = diff[diff['exit_fz'] != diff['exit_cur']]
res['extended_positions_valid_main'] = dict(n_common=int(len(com)), n_changed=int(len(ext)), n_only_cur=int(len(a.index.difference(b.index))), n_only_fz=int(len(b.index.difference(a.index))),
                                            ret_diff_mean=float((ext['ret_fz'] - ext['ret_cur']).mean()) if len(ext) else None,
                                            list=[dict(code=str(r.code), exit_cur=str(r.exit_cur.date()), exit_fz=str(r.exit_fz.date()), ret_cur=float(r.ret_cur), ret_fz=float(r.ret_fz)) for r in ext.itertuples()])
yr = lambda nav: {int(y): float(v) for y, v in (nav.loc[TB:DE].groupby(nav.loc[TB:DE].index.year).last().pct_change().dropna()).items()}
res['yearly_valid'] = dict(e0050=yr(bench), **{nm: yr(LG[nm][0]) for nm in NM})
if not DRY:
    df = pd.DataFrame({nm: LG[nm][0].loc[TB:] for nm in NM}); df['0050'] = bench.loc[TB:] / bench.loc[TB] * FCAP[1e6]
    df.round(2).to_csv(HERE / 'nav_valid_frozen_vs_current.csv.gz')
    LG['FZ'][1].drop(columns=['j']).round(6).to_csv(HERE / 'valid_trades_frozen.csv.gz', index=False)
# ---- V3 禁買聯集（現行與凍結格各自最賺 5 筆期間）
BLK = {j: list(v) for j, v in s2lib.block_from(LG['CUR'][1], 5)[0].items()}
for j, v in s2lib.block_from(LG['FZ'][1], 5)[0].items():
    BLK.setdefault(j, []).extend(v)
res['V3_block_union'] = {str(P.COLS[j]): [[str(P.IDX[a_].date()), str(P.IDX[c_].date())] for a_, c_ in v] for j, v in BLK.items()}
del LG, SG0, F0; gc.collect()

# ---- 20 條路徑
PATH = {}
for s in L.SHIFTS:
    SG = L.signal(P, U, RT, s)
    FX = L.fresh_from(SG)
    for cap in L.CAPS:
        key = f'{int(cap/1e4)}萬|+{s}'
        navs = {}
        for nm in NM:
            nav, lg, st = L.sim(P, FX, U, cap=FCAP[cap], cell=CELL[nm])
            PATH.setdefault(f'{nm}|fresh', {})[key] = dict(valid=cg(nav, 'valid'), valid_dd=stlib.maxdd(nav, TB, DE), y2022_2023=cg(nav, 'y2022_2023'), since2024=cg(nav, 'since2024'),
                                                           seg=L.seg_dd(nav), avg_stockfrac=sfm(st), n_pos=int(len(lg)), hold_periods=L.hold_periods(lg, FX['sigrows'])['mean'],
                                                           top5_share=L.top5_share(lg)['share_of_trade_pnl'])
            navs[nm] = nav; del lg, st
            PATH.setdefault(f'{nm}|blk', {})[key] = dict(valid=cg(L.sim(P, FX, U, cap=FCAP[cap], block=BLK, cell=CELL[nm])[0], 'valid'))
            nav, lg, st = L.sim(P, SG, U, cap=cap, cell=CELL[nm])
            PATH.setdefault(f'{nm}|cont', {})[key] = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE), train=stlib.cagr(nav, TA, TB),
                                                          avg_stockfrac=sfm(st, D0, DE), roll252_sr_neg=L.roll_sr_neg(nav), top5_share=L.top5_share(lg)['share_of_trade_pnl'],
                                                          hold_periods=L.hold_periods(lg, SG['sigrows'])['mean']); del nav, lg, st
        lam = PATH['FZ|fresh'][key]['avg_stockfrac'] / PATH['CUR|fresh'][key]['avg_stockfrac']
        sc = L.scaled_current(navs['CUR'], bench, lam, TB, DE)
        PATH.setdefault('SCALED|fresh', {})[key] = dict(valid=stlib.cagr(sc, TB, DE), valid_dd=stlib.maxdd(sc, TB, DE), lam=float(lam)); del sc
        del navs
    del SG, FX; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
res['paths'] = PATH
keys = list(PATH['CUR|fresh'])


def pair(a, b, f, sub=None):
    ga = np.array([PATH[a][k][f][sub] if sub else PATH[a][k][f] for k in keys]); gb = np.array([PATH[b][k][f][sub] if sub else PATH[b][k][f] for k in keys])
    d = (ga - gb) * 100
    return dict(median=float(np.median(d)), npos=int((d > 0).sum()), min=float(d.min()), max=float(d.max()), a_median=float(np.median(ga)), b_median=float(np.median(gb)))


expo = dict(current=cont_std['CUR']['avg_stockfrac'], frozen=cont_std['FZ']['avg_stockfrac']); expo['diff_pp'] = (expo['frozen'] - expo['current']) * 100
trig = bool(abs(expo['diff_pp']) > 3.0)
pv = dict(valid=pair('FZ|fresh', 'CUR|fresh', 'valid'), valid_dd=pair('FZ|fresh', 'CUR|fresh', 'valid_dd'), y2022_2023=pair('FZ|fresh', 'CUR|fresh', 'y2022_2023'),
          since2024=pair('FZ|fresh', 'CUR|fresh', 'since2024'), seg={sg: pair('FZ|fresh', 'CUR|fresh', 'seg', sg) for sg in L.SEGV},
          blk=pair('FZ|blk', 'CUR|blk', 'valid'), stockfrac=pair('FZ|fresh', 'CUR|fresh', 'avg_stockfrac'),
          hold_periods=pair('FZ|fresh', 'CUR|fresh', 'hold_periods'), top5_share=pair('FZ|fresh', 'CUR|fresh', 'top5_share'),
          R2_vs_scaled=pair('FZ|fresh', 'SCALED|fresh', 'valid'), scaled_vs_current=pair('SCALED|fresh', 'CUR|fresh', 'valid'),
          cont={f: pair('FZ|cont', 'CUR|cont', f) for f in ('since2019', 'full', 'maxdd', 'train', 'avg_stockfrac', 'roll252_sr_neg', 'top5_share', 'hold_periods')})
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
    print(json.dumps(pv, ensure_ascii=False)); print(json.dumps(res['cont_std_2015'], ensure_ascii=False)); print(res['meta'])
