#!/usr/bin/env python3
"""S142 訓練期：兩個家族各自對自己的 CUR，各 20 條路徑（5 種資金 × 4 個位移），全期連續模擬、只量訓練窗 2016-01-29 → 2021-12-30。
買進家族（7 格，上市池）對 CUR_B（全 0050）；避開家族（4 格）對 CUR_A（正式 SURGE E0）。每個家族依 PREREG（S25）各凍結 1 格，寫 FROZEN.txt＋FROZEN.sha256。
另算（描述）：買進家族各格訓練窗與 SURGE 的日／月報酬相關、減 CUR_B 後的超額相關。
PREREG.txt 的 sha256 與登記時程式碼 sha256 必須相符；FROZEN.txt 已存在就拒絕重跑。python3 -I -B train.py [--dry]
乾跑 --dry：所有格名單換成 CUR（不看任何格的報酬），1 條路徑，輸出到 scratchpad，不寫 FROZEN。"""
import sys, json, hashlib, time, resource, gc, datetime, re
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s142lib as L
from s142lib import s10lib, stlib, B

H = Path(__file__).resolve().parent
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 sha256 不符'
    for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', (H / 'PREREG.txt').read_text()):
        assert sha((H / n) if not n.startswith('../') else (H / n).resolve()) == v, f'{n} 在登記後被改過'
    assert not (H / 'FROZEN.txt').exists(), 'FROZEN.txt 已存在，拒絕重跑'
    PSHA = (H / 'PREREG.sha256').read_text().split()[0]
else:
    PSHA = 'DRY'
OUT = L.SCR / 'dry' if DRY else H
OUT.mkdir(parents=True, exist_ok=True)
CAPS = (1e6,) if DRY else L.CAPS
SHIFTS = (0,) if DRY else L.SHIFTS
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
P, UA, UT, RT = B.load()
EV = L.Events(P)
print('載入完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB, T18 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01')


def tr_metrics(nav, lg, st):
    x = lg[(lg['ent_date'] > TA) & (lg['ent_date'] <= TB)] if len(lg) else lg
    return dict(train=stlib.cagr(nav, TA, TB), train_dd=stlib.maxdd(nav, TA, TB), y1618=stlib.cagr(nav, TA, T18), y1921=stlib.cagr(nav, T18, TB),
                n_trades=int(len(x)), avg_stockfrac=float(np.nanmean(st['stockfrac'].loc[TA:TB].to_numpy())), avg_npos=float(st['avg_npos']))


def signal(c, s, S0):
    if c == 'CUR_B' or (DRY and c in L.BUY):
        return L.cur_signal(P, RT, s), UT
    if c == 'CUR_A' or (DRY and c in L.AVOID):
        return S0, UT
    if c in L.BUY:
        return L.buy_signal(P, UT, RT, EV, c, s), UT
    return L.avoid_signal(P, UT, RT, EV, c, s, S0=S0), UT


ALL = ('CUR_B', 'CUR_A') + L.CELLS
M = {c: {} for c in ALL}
CORR = {}
nav_cur = nav_e0 = None
for s in SHIFTS:
    S0 = s10lib.make_signal_s10(P, UT, RT, shift=s)
    for c in ALL:
        S, U = signal(c, s, S0)
        for cap in CAPS:
            nav, lg, st = L.sim(P, S, U, cap=cap)
            M[c][f'{int(cap/1e4)}萬|+{s}'] = tr_metrics(nav, lg, st)
            if s == 0 and cap == 1e6:
                if c == 'CUR_B':
                    nav_cur = nav
                elif c == 'CUR_A':
                    nav_e0 = nav
                elif c in L.BUY:
                    r = nav.loc[TA:TB].pct_change().dropna(); re_ = nav_e0.loc[TA:TB].pct_change().dropna(); rc = nav_cur.loc[TA:TB].pct_change().dropna()
                    mo = lambda n: n.loc[TA:TB].resample('ME').last().pct_change().dropna()
                    CORR[c] = dict(daily=float(r.corr(re_)), monthly=float(mo(nav).corr(mo(nav_e0))), daily_excess=float((r - rc).corr(re_ - rc)),
                                   monthly_excess=float((mo(nav) - mo(nav_cur)).corr(mo(nav_e0) - mo(nav_cur))))
            del nav, lg, st
        del S; gc.collect()
    del S0
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

keys = list(M['CUR_B'])
g = lambda c, f: np.array([M[c][k][f] for k in keys])
res = dict(PREREG_sha256=PSHA, dry=DRY, window=dict(train=[str(TA.date()), str(TB.date())]), paths=M, summary={}, corr_with_surge_train=CORR)
for c in ALL:
    o = dict(train_median=float(np.median(g(c, 'train'))), train_dd_median=float(np.median(g(c, 'train_dd'))), n_trades_median=float(np.median(g(c, 'n_trades'))),
             avg_stockfrac_median=float(np.median(g(c, 'avg_stockfrac'))), avg_npos_median=float(np.median(g(c, 'avg_npos'))))
    if c in L.CELLS:
        base = 'CUR_B' if c in L.BUY else 'CUR_A'
        d = (g(c, 'train') - g(base, 'train')) * 100
        o.update(base=base, paired_median_pp=float(np.median(d)), npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), paired_min_pp=float(d.min()), paired_max_pp=float(d.max()),
                 paired_dd_median_pp=float(np.median((g(c, 'train_dd') - g(base, 'train_dd')) * 100)),
                 y1618_median_pp=float(np.median((g(c, 'y1618') - g(base, 'y1618')) * 100)), y1921_median_pp=float(np.median((g(c, 'y1921') - g(base, 'y1921')) * 100)))
    res['summary'][c] = o
sel = {}
for fam, cells in (('BUY', tuple(L.BUY)), ('AVOID', tuple(L.AVOID))):
    order = sorted(cells, key=lambda c: (res['summary'][c]['paired_median_pp'], res['summary'][c]['n_ge025'], -L.CELLS.index(c)), reverse=True)
    top = order[0]; ts = res['summary'][top]
    t0 = bool(ts['paired_median_pp'] >= 1.0 and ts['n_ge025'] >= 14)
    sel[fam] = dict(order=order, frozen=top, T0_pass=t0, T0_text=f"T0：成對差中位數 {ts['paired_median_pp']:+.2f} 個百分點、≥ +0.25 的路徑 {ts['n_ge025']}/20")
res['selection'] = sel
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(OUT / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
for c in ALL:
    print(c, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in res['summary'][c].items()}, flush=True)
print('選擇', json.dumps(sel, ensure_ascii=False))
if not DRY:
    lines = ['S142 凍結格（訓練期 2016-02～2021-12 選定；之後不得換格，驗證期只跑一次）',
             f'寫入時間 {datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}', f'PREREG_sha256 {PSHA}', f'results_train.json sha256 {sha(OUT / "results_train.json")}']
    for fam in ('BUY', 'AVOID'):
        x = sel[fam]; ts = res['summary'][x['frozen']]
        lines += [f'FROZEN_{fam} {x["frozen"]}', f'T0_{fam} {x["T0_pass"]}', x['T0_text'],
                  f"{fam} 排序：" + '；'.join(f"{c} {res['summary'][c]['paired_median_pp']:+.2f}（{res['summary'][c]['n_ge025']}/20）" for c in x['order'])]
    lines.append('說明：T0 不過仍凍結第一名跑驗證期，只作描述，該家族判定必為不通過（PREREG 第七節）。')
    txt = '\n'.join(lines) + '\n'
    (H / 'FROZEN.txt').write_text(txt)
    (H / 'FROZEN.sha256').write_text(f'{hashlib.sha256(txt.encode()).hexdigest()}  FROZEN.txt\n')
    print(txt)
print(res['meta'])
