#!/usr/bin/env python3
"""S148 訓練期：CUR（全 0050）＋12 格自營商避險買賣超反指標訊號，各 20 條路徑（5 種資金 × 4 個位移），全期連續模擬、只量訓練窗
（2016-02-01 前最後交易日 → 2021-12-30，＝訊號 2016-02～2021-12）。依 PREREG 選擇規則（S25）選一格凍結，寫 FROZEN.txt＋FROZEN.sha256。
另算（描述）：各格訓練窗與正式 SURGE（E0）的日／月報酬相關、超額（減 CUR）相關；各格訓練窗交易數、平均持股比例。
PREREG.txt 的 sha256 與登記時程式碼 sha256 必須相符；FROZEN.txt 已存在就拒絕重跑。python3 -I -B train.py [--dry]
乾跑 --dry：只跑 CUR 與 1 格（該格名單換成 CUR）、1 條路徑測程式，輸出到 scratchpad，不寫 FROZEN。"""
import sys, json, hashlib, time, resource, gc, datetime, re
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s148lib as L
from s148lib import s10lib, stlib

H = Path(__file__).resolve().parent
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 sha256 不符'
    PRT = (H / 'PREREG.txt').read_text()
    for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', PRT):
        assert sha(H / n) == v, f'{n} 在登記後被改過'
    assert not (H / 'FROZEN.txt').exists(), 'FROZEN.txt 已存在，拒絕重跑'
    PSHA = (H / 'PREREG.sha256').read_text().split()[0]
else:
    PSHA = 'DRY'
OUT = L.SCR / 'dry' if DRY else H
OUT.mkdir(parents=True, exist_ok=True)
CELLS = L.CELLS[:1] if DRY else L.CELLS
CAPS = (1e6,) if DRY else L.CAPS
SHIFTS = (0,) if DRY else L.SHIFTS
assert DRY or len(CELLS) == 12
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = L.load()
SB = L.HF(P)
print('載入完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB, T18 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01')


def tr_metrics(nav, lg, st):
    x = lg[(lg['sig_date'] > TA) & (lg['sig_date'] <= TB)] if len(lg) else lg
    return dict(train=stlib.cagr(nav, TA, TB), train_dd=stlib.maxdd(nav, TA, TB), y1618=stlib.cagr(nav, TA, T18), y1921=stlib.cagr(nav, T18, TB),
                n_trades=int(len(x)), avg_stockfrac=float(np.nanmean(st['stockfrac'].loc[TA:TB].to_numpy())))


# SURGE（正式 E0）訓練窗主跑：相關性描述用
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
navE0 = L.sim(P, S0, UT)[0]
del S0
rE0 = navE0.loc[TA:TB].pct_change().dropna()
M = {c: {} for c in ('CUR',) + tuple(CELLS)}
CORR = {}
navCUR = None
for s in SHIFTS:
    for c in M:
        S = L.make_signal(P, UA, SB, RT, 'CUR' if DRY else c, shift=s)   # 乾跑一律換成 CUR（不看任何格的報酬）
        for cap in CAPS:
            nav, lg, st = L.sim(P, S, UA, cap=cap)
            M[c][f'{int(cap/1e4)}萬|+{s}'] = tr_metrics(nav, lg, st)
            if s == 0 and cap == 1e6:
                if c == 'CUR':
                    navCUR = nav
                else:
                    r = nav.loc[TA:TB].pct_change().dropna(); rc = navCUR.loc[TA:TB].pct_change().dropna()
                    mo = lambda n: n.loc[TA:TB].resample('ME').last().pct_change().dropna()
                    CORR[c] = dict(daily=float(r.corr(rE0)), monthly=float(mo(nav).corr(mo(navE0))),
                                   daily_excess_vs_cur=float((r - rc).corr(rE0 - rc)), monthly_excess_vs_cur=float((mo(nav) - mo(navCUR)).corr(mo(navE0) - mo(navCUR))))
            del nav, lg, st
        del S; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

keys = list(M['CUR'])
g = lambda c, f: np.array([M[c][k][f] for k in keys])
res = dict(PREREG_sha256=PSHA, dry=DRY, window=dict(train=[str(TA.date()), str(TB.date())], y1618=[str(TA.date()), str(T18.date())], y1921=[str(T18.date()), str(TB.date())]),
           paths=M, summary={}, corr_with_surge_train_100w_shift0=CORR,
           surge_train=dict(cagr=stlib.cagr(navE0, TA, TB), maxdd=stlib.maxdd(navE0, TA, TB)))
for c in M:
    o = dict(train_median=float(np.median(g(c, 'train'))), train_min=float(g(c, 'train').min()), train_max=float(g(c, 'train').max()),
             train_dd_median=float(np.median(g(c, 'train_dd'))), n_trades_median=float(np.median(g(c, 'n_trades'))), avg_stockfrac_median=float(np.median(g(c, 'avg_stockfrac'))))
    if c != 'CUR':
        d = (g(c, 'train') - g('CUR', 'train')) * 100
        dd = (g(c, 'train_dd') - g('CUR', 'train_dd')) * 100
        d1 = (g(c, 'y1618') - g('CUR', 'y1618')) * 100
        d2 = (g(c, 'y1921') - g('CUR', 'y1921')) * 100
        o.update(paired_median_pp=float(np.median(d)), npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), paired_min_pp=float(d.min()), paired_max_pp=float(d.max()),
                 paired_dd_median_pp=float(np.median(dd)), y1618_median_pp=float(np.median(d1)), y1921_median_pp=float(np.median(d2)))
    res['summary'][c] = o

# ---- 選擇（PREREG 第七節；S25）
order = sorted(CELLS, key=lambda c: (res['summary'][c]['paired_median_pp'], res['summary'][c]['n_ge025'], -CELLS.index(c)), reverse=True)
top = order[0]; ts = res['summary'][top]
t0 = bool(ts['paired_median_pp'] >= 1.0 and ts['n_ge025'] >= 14)
res['selection'] = dict(order=order, frozen=top, T0_pass=t0, T0_text=f"T0：成對差中位數 {ts['paired_median_pp']:+.2f} 個百分點、≥ +0.25 的路徑 {ts['n_ge025']}/20")
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(OUT / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
for c in M:
    o = res['summary'][c]
    print(c, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in o.items()}, flush=True)
print('選擇', json.dumps(res['selection'], ensure_ascii=False))
if not DRY:
    lines = ['S148 凍結格（訓練期 2016-02～2021-12 選定；之後不得換格，驗證期只跑一次）',
             f'寫入時間 {datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}',
             f'PREREG_sha256 {PSHA}',
             f'results_train.json sha256 {sha(OUT / "results_train.json")}',
             f'FROZEN_CELL {top}',
             f'T0_PASS {t0}',
             f'MAIN_CANDIDATE {L.MAIN_CANDIDATE}（事前指定的假說代表；判定對象是 FROZEN_CELL）',
             res['selection']['T0_text'],
             f"訓練窗年化中位數 {ts['train_median']*100:.2f}%（CUR 全 0050 {res['summary']['CUR']['train_median']*100:.2f}%）；回撤中位數 {ts['train_dd_median']*100:.2f}%",
             '排序（成對差中位數，個百分點）：' + '；'.join(f"{c} {res['summary'][c]['paired_median_pp']:+.2f}（{res['summary'][c]['n_ge025']}/20）" for c in order),
             '說明：T0 不過仍凍結第一名跑驗證期，只作描述，總判定必為不通過（PREREG 第七節）。']
    txt = '\n'.join(lines) + '\n'
    (H / 'FROZEN.txt').write_text(txt)
    fsha = hashlib.sha256(txt.encode()).hexdigest()
    (H / 'FROZEN.sha256').write_text(f'{fsha}  FROZEN.txt\n')
    print('凍結', top, 'T0', t0, fsha)
print(res['meta'])
