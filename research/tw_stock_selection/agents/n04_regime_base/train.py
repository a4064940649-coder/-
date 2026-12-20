#!/usr/bin/env python3
"""N04 訓練期（PREREG 第六節；照 S25 結構）：RB_HALF、RB_ZERO 兩格，各配 STATIC（同訓練窗 w̄ 的固定混合），另 CUR、E0 對照，各 20 條路徑
（位移 0～3 × 60／80／100／150／200 萬），全期連續模擬、只量訓練窗（2016-02-01 前最後交易日 → 2021-12-30）。
訓練分數＝格 − STATIC 的訓練窗年化差（20 條中位數）；高者凍結，同分依 ≥ +0.25pp 路徑數，再依登記順序（RB_HALF 先）。
T0（機制，對 STATIC）與 T0（第二關，對 CUR）都記入 FROZEN；BENCH01_TARGET_VOL＝凍結格主跑訓練窗日對數報酬 std×√252。
PREREG.txt 的 sha256 須相符；CODE.sha256 列出的程式須未改；FROZEN.txt 已存在就拒絕重跑。python3 -I -B train.py [--dry]
乾跑 --dry（K5）：RB_HALF 的 w 換成 w≡1、RB_ZERO 換成亂數 w（seed 204），1 條路徑，輸出到 scratchpad/n04/dry，不寫 FROZEN、不印任何報酬。"""
import sys, json, hashlib, time, resource, gc, datetime
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import n04lib as L
from n04lib import s10lib, stlib

H = Path(__file__).resolve().parent
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
if not DRY:
    assert sha(H / 'PREREG.txt') == (H / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 sha256 不符'
    assert (H / 'CODE.sha256').exists(), 'CODE.sha256 不存在：乾跑驗收未完成'
    for ln in (H / 'CODE.sha256').read_text().split('\n'):
        if ln.strip():
            v, n = ln.split()
            assert sha(H / n) == v, f'{n} 在乾跑驗收後被改過'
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
P, UA, UT, RT = L.load()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB, T18 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01')
tdates, tstate = L.taiex_state()
ON = L.target_on(P.IDX, tdates, tstate)
RF, RF_LAST = L.rf_daily(P.IDX)
DRYW = {'RB_HALF': np.ones(P.T), 'RB_ZERO': L.dry_random_w(P.IDX, 204)} if DRY else {}
MX = L.Mixer(P, ON, RF, dry_w=DRYW)
WBAR = {L.STATIC_OF[c]: L.window_mean_w(P.IDX, MX.w_of(c), TA, TB) for c in L.CELLS}
MX.wbar = WBAR
idx = pd.DatetimeIndex(P.IDX); trm = (idx > TA) & (idx <= TB)
off_train = int((~ON[trm]).sum())
assert DRY or off_train > 0, '訓練窗內 D_MA200B 沒有任何 off 期間：資料不足（PREREG 第十節）'
print('載入完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', '訓練窗 off 天數', off_train, flush=True)

RUN = ('CUR', 'E0') + L.CELLS + tuple(L.STATIC_OF[c] for c in L.CELLS)


def tr_metrics(nav, lg):
    x = lg[(lg['sig_date'] > TA) & (lg['sig_date'] <= TB)] if len(lg) else lg
    return dict(train=stlib.cagr(nav, TA, TB), train_dd=stlib.maxdd(nav, TA, TB), y1618=stlib.cagr(nav, TA, T18), y1921=stlib.cagr(nav, T18, TB), n_trades=int(len(x)))


M = {c: {} for c in RUN}
MAINNAV = {}
for s in SHIFTS:
    S0 = s10lib.make_signal_s10(P, UT, RT, shift=s)
    SC = L.empty_signal(P)
    for c in RUN:
        S, U = (SC, UA) if c == 'CUR' else (S0, UT)
        mix = MX.get(c)
        for cap in CAPS:
            keep = (id(P.E50), id(P.E50O), id(P.E50O_raw), id(P.E50C_raw))
            nav, lg, st = L.sim(P, S, U, mix, cap=cap)
            assert L.restored_ok(P, keep), '替換後未還原'
            M[c][f'{int(cap/1e4)}萬|+{s}'] = tr_metrics(nav, lg)
            if s == 0 and cap == 1e6:
                MAINNAV[c] = nav
            del nav, lg, st
    del S0, SC; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

keys = list(M['CUR'])
g = lambda c, f: np.array([M[c][k][f] for k in keys])


def pair(a, b, f='train'):
    d = (g(a, f) - g(b, f)) * 100
    return dict(median=float(np.median(d)), npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), min=float(d.min()), max=float(d.max()))


res = dict(PREREG_sha256=PSHA, dry=DRY, window=dict(train=[str(TA.date()), str(TB.date())]), rf_last_month=RF_LAST, wbar_train=WBAR,
           off_days_train=off_train, n_paths=len(keys), paths=M, summary={})
for c in RUN:
    res['summary'][c] = dict(train_median=float(np.median(g(c, 'train'))), train_dd_median=float(np.median(g(c, 'train_dd'))), n_trades_median=float(np.median(g(c, 'n_trades'))))
for c in L.CELLS:
    st_ = L.STATIC_OF[c]
    res['summary'][c].update(vs_static=pair(c, st_), vs_cur=pair(c, 'CUR'), vs_e0=pair(c, 'E0'), dd_vs_static=pair(c, st_, 'train_dd'),
                             y1618_vs_static=pair(c, st_, 'y1618'), y1921_vs_static=pair(c, st_, 'y1921'))
res['summary']['E0'].update(vs_cur=pair('E0', 'CUR'))

# ---- 選擇（第六節）
CELLS = list(L.CELLS)
order = sorted(CELLS, key=lambda c: (res['summary'][c]['vs_static']['median'], res['summary'][c]['vs_static']['n_ge025'], -CELLS.index(c)), reverse=True)
top = order[0]; ts = res['summary'][top]
t0_mech = bool(ts['vs_static']['median'] >= 1.0 and ts['vs_static']['n_ge025'] >= 14 * len(keys) / 20)
t0_cur = bool(ts['vs_cur']['median'] >= 1.0 and ts['vs_cur']['n_ge025'] >= 14 * len(keys) / 20)
rmain = np.log(MAINNAV[top].loc[TA:TB]).diff().dropna()
tvol = float(rmain.std(ddof=1) * np.sqrt(252))
res['selection'] = dict(order=order, frozen=top, T0_mech_pass=t0_mech, T0_cur_pass=t0_cur, BENCH01_TARGET_VOL=tvol,
                        T0_mech_text=f"T0（對 STATIC）：中位數 {ts['vs_static']['median']:+.2f}pp、≥ +0.25pp 路徑 {ts['vs_static']['n_ge025']}/{len(keys)}",
                        T0_cur_text=f"T0（對 CUR）：中位數 {ts['vs_cur']['median']:+.2f}pp、≥ +0.25pp 路徑 {ts['vs_cur']['n_ge025']}/{len(keys)}")
res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss())
(OUT / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
if DRY:
    # 乾跑：不印任何報酬；只印結構檢查
    print('DRY 檢查', json.dumps(dict(n_paths=len(keys), cells=list(M), all_finite=bool(all(np.isfinite(v) for c in M for k in keys for v in M[c][k].values())),
                                     wbar_keys=list(WBAR), file=str(OUT / 'results_train.json')), ensure_ascii=False))
else:
    for c in RUN:
        print(c, json.dumps(res['summary'][c], ensure_ascii=False), flush=True)
    print('選擇', json.dumps(res['selection'], ensure_ascii=False))
    lines = ['N04 凍結格（訓練期 2016-02～2021-12 選定；之後不得換格，驗證期只跑一次）',
             f'寫入時間 {datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}',
             f'PREREG_sha256 {PSHA}',
             f'results_train.json sha256 {sha(OUT / "results_train.json")}',
             f'FROZEN_CELL {top}',
             f'T0_MECH_PASS {t0_mech}',
             f'T0_CUR_PASS {t0_cur}',
             f'WBAR_TRAIN_STATIC_HALF {WBAR["STATIC_HALF"]!r}',
             f'WBAR_TRAIN_STATIC_ZERO {WBAR["STATIC_ZERO"]!r}',
             f'BENCH01_TARGET_VOL {tvol!r}（凍結格主跑 100 萬、位移 0，訓練窗日對數報酬 std×√252；來源：訓練段 2016-02～2021-12）',
             f'RF_LAST_MONTH {RF_LAST}',
             f'MAIN_CANDIDATE {L.MAIN_CANDIDATE}（事前指定的主格；判定對象是 FROZEN_CELL）',
             res['selection']['T0_mech_text'], res['selection']['T0_cur_text'],
             '排序（對 STATIC 中位數）：' + '；'.join(f"{c} {res['summary'][c]['vs_static']['median']:+.2f}（{res['summary'][c]['vs_static']['n_ge025']}/20）" for c in order),
             '說明：T0 不過仍凍結第一名跑驗證期，只作描述，總判定必為不通過（PREREG 第六節）。']
    txt = '\n'.join(lines) + '\n'
    (H / 'FROZEN.txt').write_text(txt)
    fsha = hashlib.sha256(txt.encode()).hexdigest()
    (H / 'FROZEN.sha256').write_text(f'{fsha}  FROZEN.txt\n')
    print('凍結', top, fsha)
print(res['meta'])
