#!/usr/bin/env python3
"""S107 訓練期：現行＋4 格（Q1～Q4），各 20 條路徑（5 種資金 × 4 個位移），2015-07 起連續模擬、只量訓練窗
（2016-02-01 前最後交易日 → 2022-01-01 前最後交易日＝訊號 2016-02～2021-12）。依 PREREG：分數＝成對差中位數；最高者凍結；T0 過才 selected＝該格，否則「不改」。
每格另報：持股比例差、對「同曝險縮放的現行」差、訓練窗滾動一年 SR<0 比例差、前 5% 交易損益占比差、被排除／被加入交易的事後績效（標準路徑）。
PREREG 與程式碼 sha256 必須相符；FROZEN.json 已存在就拒絕。--dry：所有格換成恆等，只測流程，不寫檔。python3 -I -B train.py [--dry]"""
import sys, json, hashlib, time, resource, gc, datetime
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    PSHA = sha(H / 'PREREG.json'); assert PSHA == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.json 與 sha256 不符'
    for ln in (H / 'code.sha256').read_text().splitlines():
        h, f = ln.split(); assert sha(H / f) == h, f'{f} 在登記後被改過'
    assert not (H / 'FROZEN.json').exists(), 'FROZEN.json 已存在，拒絕重跑'
else:
    PSHA = 'DRY'
import s107lib as L
from s107lib import stlib

t_all = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, U, RT = L.load()
FN = L.Fund(P)
S00 = L.signal(P, U, RT, 0)
allk = sorted(set(x['k'] + s for x in S00['info'] for s in L.SHIFTS if x['k'] + s < P.T))
IND, _ = L.industry_rows(P, allk)
FT = L.Feat(P, U, FN, IND)
del S00
print('載入完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB, T18 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01')
bench = pd.Series(P.E50, index=P.IDX)


def tr_metrics(nav, lg, st):
    x = lg[(lg['sig_date'] > TA) & (lg['sig_date'] <= TB)]
    return dict(train=stlib.cagr(nav, TA, TB), train_dd=stlib.maxdd(nav, TA, TB), y1618=stlib.cagr(nav, TA, T18), y1921=stlib.cagr(nav, T18, TB),
                n_trades=int(len(x)), avg_stockfrac=float(np.nanmean(st['stockfrac'].loc[TA:TB].to_numpy())),
                roll252_sr_neg=L.roll_sr_neg(nav.loc[TA:TB]), top5_share=L.top5_share(x)['share_of_trade_pnl'] if len(x) > 5 else float('nan'))


def ex_0050(lg):
    return lg['ret'].to_numpy() - (bench.reindex(pd.DatetimeIndex(lg['exit_date'])).to_numpy() / bench.reindex(pd.DatetimeIndex(lg['ent_date'])).to_numpy() - 1)


def tstats(y):
    if not len(y):
        return dict(n=0)
    ex = ex_0050(y)
    return dict(n=int(len(y)), win=float((y['ret'] > 0).mean()), mean_ret=float(y['ret'].mean()), median_ret=float(y['ret'].median()), pnl_sum=float(y['pnl'].sum()),
                mean_ex_0050=float(np.nanmean(ex)), median_ex_0050=float(np.nanmedian(ex)), codes=[str(c) for c in y.sort_values('ret', ascending=False)['code'].head(8)])


def fwd(P, pairs, h=21):
    """被排除／被加入名單（不論是否買到）：訊號日次日開盤 → h 個交易日後收盤的還原報酬（用還原收盤近似：G[k+h]/G[k]）。"""
    v = [P.G[min(k + h, P.T - 1), j] / P.G[k, j] - 1 for j, k in pairs if k + 1 < P.T]
    v = np.array([z for z in v if np.isfinite(z)])
    return dict(n=int(len(v)), mean=float(v.mean()) if len(v) else None, median=float(np.median(v)) if len(v) else None, win=float((v > 0).mean()) if len(v) else None)


CELLS = ('CUR',) + L.CELL_ORDER
M = {c: {} for c in CELLS}; REC = {}; NAVC = {}; EXCL = {}
for s in L.SHIFTS:
    S = L.signal(P, U, RT, s)
    for c in CELLS:
        rec = None
        if c == 'CUR':
            S2 = S
        else:
            S2, rec = L.apply_cell(P, U, RT, S, FT, c, dry=DRY)
            if s == 0:
                rr = [r for r in rec if TA < P.IDX[r['k']] <= TB]
                REC[c] = dict(n_orig=sum(len(r['orig']) for r in rr), n_removed=sum(len(r['removed']) for r in rr), n_added=sum(len(r['added']) for r in rr),
                              months_changed=sum(1 for r in rr if r['removed'] or r['added']))
        for cap in L.CAPS:
            key = f'{int(cap/1e4)}萬|+{s}'
            nav, lg, st = L.sim(P, S2, U, cap=cap)
            M[c][key] = tr_metrics(nav, lg, st)
            if c == 'CUR':
                NAVC[key] = nav
            else:
                lam = M[c][key]['avg_stockfrac'] / M['CUR'][key]['avg_stockfrac']
                sc = L.scaled_current(NAVC[key], bench, lam, TA, TB)
                M[c][key].update(scaled_train=stlib.cagr(sc, TA, TB), lam=float(lam))
            if s == 0 and cap == 1e6:
                if c == 'CUR':
                    LG0 = lg
                else:
                    rm, ad = L.rec_sets([r for r in rec if TA < P.IDX[r['k']] <= TB])
                    cur_tr = LG0[(LG0['sig_date'] > TA) & (LG0['sig_date'] <= TB)]
                    var_tr = lg[(lg['sig_date'] > TA) & (lg['sig_date'] <= TB)]
                    isrm = np.array([(int(j), int(k)) in rm for j, k in zip(cur_tr['j'], cur_tr['sig_t'])], bool)
                    isad = np.array([(int(j), int(k)) in ad for j, k in zip(var_tr['j'], var_tr['sig_t'])], bool)
                    EXCL[c] = dict(removed_trades_in_current=tstats(cur_tr[isrm]), kept_trades_in_current=tstats(cur_tr[~isrm]), added_trades_in_variant=tstats(var_tr[isad]),
                                   removed_names_fwd21=fwd(P, rm), added_names_fwd21=fwd(P, ad))
            del nav, lg, st
        del S2; gc.collect()
    del S; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
del NAVC

keys = list(M['CUR']); assert len(keys) == 20
g = lambda c, f: np.array([M[c][k][f] for k in keys])
res = dict(PREREG_sha256=PSHA, dry=DRY, window=dict(train=[str(TA.date()), str(TB.date())]), paths=M, summary={}, rule_effect_shift0=REC, excluded_trades_std=EXCL)
for c in CELLS:
    o = dict(train_median=float(np.median(g(c, 'train'))), train_min=float(g(c, 'train').min()), train_max=float(g(c, 'train').max()),
             train_dd_median=float(np.median(g(c, 'train_dd'))), n_trades_median=float(np.median(g(c, 'n_trades'))), avg_stockfrac_median=float(np.median(g(c, 'avg_stockfrac'))),
             roll252_sr_neg_median=float(np.nanmedian(g(c, 'roll252_sr_neg'))), top5_share_median=float(np.nanmedian(g(c, 'top5_share'))))
    if c != 'CUR':
        pd_ = lambda f: (g(c, f) - g('CUR', f)) * 100
        d = pd_('train'); dd = pd_('train_dd'); d1 = pd_('y1618'); d2 = pd_('y1921')
        dsc = (g(c, 'train') - g(c, 'scaled_train')) * 100
        o.update(paired_median_pp=float(np.median(d)), npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), paired_min_pp=float(d.min()), paired_max_pp=float(d.max()),
                 paired_dd_median_pp=float(np.median(dd)), y1618_median_pp=float(np.median(d1)), y1921_median_pp=float(np.median(d2)),
                 stockfrac_diff_median_pp=float(np.median(pd_('avg_stockfrac'))),
                 vs_scaled_current_median_pp=float(np.median(dsc)), vs_scaled_current_npos=int((dsc > 0).sum()), lam_median=float(np.median(g(c, 'lam'))),
                 roll252_sr_neg_diff_median_pp=float(np.nanmedian(pd_('roll252_sr_neg'))), top5_share_diff_median_pp=float(np.nanmedian(pd_('top5_share'))))
    res['summary'][c] = o

NC = list(L.CELL_ORDER)
order = sorted(NC, key=lambda c: (res['summary'][c]['paired_median_pp'], res['summary'][c]['n_ge025'], -NC.index(c)), reverse=True)
top = order[0]; ts = res['summary'][top]
t0 = bool(ts['paired_median_pp'] >= 1.0 and ts['n_ge025'] >= 14)
selected = top if t0 else '不改'
res['selection'] = dict(order=order, top=top, T0_pass=t0, selected=selected, frozen_for_validation=top,
                        T0_text=f"T0：成對中位數 {ts['paired_median_pp']:+.2f} 個百分點、≥ +0.25 的路徑 {ts['n_ge025']}/20")
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
for c in CELLS:
    o = res['summary'][c]
    print(c, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in o.items()}, REC.get(c), flush=True)
print('選擇', json.dumps(res['selection'], ensure_ascii=False)); print(res['meta'])
if DRY:
    assert all(abs(res['summary'][c]['paired_median_pp']) < 1e-12 and res['summary'][c]['paired_min_pp'] == 0 and res['summary'][c]['paired_max_pp'] == 0 for c in L.CELL_ORDER), '乾跑應全為 0'
    print('乾跑通過（所有格與現行完全相同）')
else:
    (H / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    FZ = dict(written_at=datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), PREREG_sha256=PSHA, selected=selected, frozen_for_validation=top, T0_pass=t0, selection=res['selection'],
              train_summary=ts, train_summary_cur=res['summary']['CUR'],
              note='凍結後 validate.py 只跑一次；不得換格。selected＝「不改」時仍以訓練期分數最高的格跑驗證期，只作描述，總判定不通過。')
    txt = json.dumps(FZ, ensure_ascii=False, indent=1, default=str)
    (H / 'FROZEN.json').write_text(txt)
    fsha = hashlib.sha256(txt.encode()).hexdigest()
    (H / 'FROZEN.sha256').write_text(f'{fsha}  FROZEN.json\n')
    print('凍結', top, 'selected', selected, 'T0', t0, fsha)
