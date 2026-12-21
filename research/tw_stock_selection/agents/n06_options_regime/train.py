#!/usr/bin/env python3
"""N06 訓練期（PREREG 第六節；MON_PREREG_N06 第七節 N06-1～N06-4）。只跑一次。
三格 OPT_OI_HALF／OPT_VOL_HALF／OPT_DOI_HALF，各配 STATIC（同訓練窗 w̄ 的固定混合，開盤執行、月初開盤拉回），另 CUR、E0、MA_HALF（N04 RB_HALF 原樣）對照；
各 20 條路徑（位移 0～3 × 60／80／100／150／200 萬），全期連續模擬、只量訓練窗 (2016-02-01 前最後交易日, 2021-12-30]。
關卡（每格全部要過）：
  T0-MECH 對 STATIC 訓練窗年化差中位數 ≥ +1pp 且 ≥ +0.25pp 路徑 ≥ 14/20；T0-CUR 對 CUR 同門檻；
  T0-E0  對 E0 Sharpe 差 > 0 路徑 ≥ 14/20，且主跑（100 萬、位移 0）訓練窗最大回撤不深於 E0（stlib.sharpe、stlib.maxdd；N06-2）；
  T0-MA  對 MA_HALF 年化差中位數 ≥ 0 且 Sharpe 差中位數 ≥ 0；
  T0-K7  主跑把「對 STATIC 貢獻最大的一段 off 期間」（N06-1：訓練窗內目標水位 < 1 的連續面板日；貢獻＝段內每日 ln 淨值比之差加總）改成 w＝1 重跑，對 STATIC 年化差仍 > 0；
  T0-OFF 訓練窗 off 段 ≥ 2 且 off 天數 ≥ 20（N06-4）。
選格：全過者中 T0-MECH 中位數最高者凍結；同分依 ≥ +0.25pp 路徑數，再依登記順序。沒有任何格全過 → FROZEN 寫「無」，整題結案，驗證期不跑。
PREREG.txt 與 CODE.sha256 須相符；FROZEN.txt 須已有「程式凍結」段且尚無 TRAIN_RESULT 段（有就拒絕重跑）；訓練結果附加在後面。python3 -I -B train.py [--dry]
乾跑 --dry（K7）：OPT_OI_HALF 的 w 換成 w≡1、OPT_VOL_HALF 換亂數（seed 206）、OPT_DOI_HALF 換 1.5−亂數、MA_HALF 換亂數（seed 206）；1 條路徑；
  輸出 scratchpad/n06/dry；不寫 FROZEN、不印任何報酬；關掉第八節 b、e 與逐年、成本 ×2 的計算。"""
import sys, json, hashlib, time, resource, gc, datetime
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import n06lib as L
from n06lib import s10lib, stlib, N4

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
    assert (H / 'FROZEN.txt').exists(), 'FROZEN.txt（程式凍結段）不存在'
    _fz = (H / 'FROZEN.txt').read_text()
    assert _fz.startswith('N06 程式凍結') and 'TRAIN_RESULT' not in _fz, 'FROZEN.txt 已有訓練段，拒絕重跑'
    assert sha(H / 'CODE.sha256')[:16] in _fz, 'FROZEN.txt 程式凍結段記的 CODE.sha256 與現檔不符'
    PSHA = (H / 'PREREG.sha256').read_text().split()[0]
else:
    PSHA = 'DRY'
OUT = L.DRYDIR if DRY else H
OUT.mkdir(parents=True, exist_ok=True)
CAPS = (1e6,) if DRY else L.CAPS
SHIFTS = (0,) if DRY else L.SHIFTS
t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)

DF = L.read_options()
ST = L.signal_states(DF)
for k, (on, have) in ST.items():
    assert have[have].index[0] < pd.Timestamp('2016-01-29'), f'{k} 暖機未在 2016-01-29 前完成（第十節）'
P, UA, UT, RT = L.load()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB, T18 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01')
idx = pd.DatetimeIndex(P.IDX)
trm = (idx > TA) & (idx <= TB)
tdates, tstate = N4.taiex_state()
MA_ON = N4.target_on(P.IDX, tdates, tstate)
ONS = {}
for c in L.CELLS:
    on, _ = ST[L.SIG_OF[c]]
    ONS[c], pos = L.panel_target(P.IDX, on.index, on.to_numpy())
    assert np.all(DF.index.values[pos[pos >= 0]] < idx.values[pos >= 0]), 'K5：目標水位用到公布日 ≥ 面板日的資料'
RF, RF_LAST = L.rf_daily(P.IDX)
if DRY:
    wr = L.dry_random_w(P.IDX, 206)
    WO = {'OPT_OI_HALF': np.ones(P.T), 'OPT_VOL_HALF': wr, 'OPT_DOI_HALF': 1.5 - wr, 'MA_HALF': wr}
else:
    WO = {}
MX = L.Mixer(P, ONS, RF, MA_ON, w_override=WO)
WBAR = {L.STATIC_OF[c]: L.window_mean_w(P.IDX, MX.w_of(c), TA, TB) for c in L.CELLS}
MX.wbar = WBAR
OFFINFO = {}
for c in L.CELLS:
    offm = (MX.w_of(c) < 1.0) & trm
    eps = L.episodes(offm)
    OFFINFO[c] = dict(off_days=int(offm.sum()), n_episodes=len(eps), eps=eps)
print('載入完成', f'{time.time()-t_all:.0f}s', rss(), 'MB', {c: (v['off_days'], v['n_episodes']) for c, v in OFFINFO.items()}, flush=True)

RUN = ('CUR', 'E0', 'MA_HALF') + L.CELLS + tuple(L.STATIC_OF[c] for c in L.CELLS)


def tr_metrics(nav, lg):
    x = lg[(lg['sig_date'] > TA) & (lg['sig_date'] <= TB)] if len(lg) else lg
    return dict(train=stlib.cagr(nav, TA, TB), train_dd=stlib.maxdd(nav, TA, TB), train_sharpe=stlib.sharpe(nav, TA, TB),
                y1618=stlib.cagr(nav, TA, T18), y1921=stlib.cagr(nav, T18, TB), n_trades=int(len(x)))


def train_nav(nav):
    return nav.loc[TA:TB].copy()          # 只保留訓練窗（不保留 2022 以後的任何淨值）


M = {c: {} for c in RUN}
MAINNAV = {}
S0MAIN = None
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
                MAINNAV[c] = train_nav(nav)
            del nav, lg, st
    if s == 0:
        S0MAIN = S0
    else:
        del S0
    del SC; gc.collect()
    print('位移', s, f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)

keys = list(M['CUR'])
NP = len(keys)
g = lambda c, f: np.array([M[c][k][f] for k in keys])


def pair(a, b, f='train', scale=100.0):
    d = (g(a, f) - g(b, f)) * scale
    return dict(median=float(np.median(d)), npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), min=float(d.min()), max=float(d.max()))


res = dict(PREREG_sha256=PSHA, dry=DRY, window=dict(train=[str(TA.date()), str(TB.date())]), rf_last_month=RF_LAST, wbar_train=WBAR,
           off_train={c: dict(off_days=v['off_days'], n_episodes=v['n_episodes']) for c, v in OFFINFO.items()}, n_paths=NP, paths=M, summary={})
for c in RUN:
    res['summary'][c] = dict(train_median=float(np.median(g(c, 'train'))), train_dd_median=float(np.median(g(c, 'train_dd'))),
                             train_sharpe_median=float(np.median(g(c, 'train_sharpe'))), n_trades_median=float(np.median(g(c, 'n_trades'))))
for c in L.CELLS:
    st_ = L.STATIC_OF[c]
    res['summary'][c].update(vs_static=pair(c, st_), vs_cur=pair(c, 'CUR'), vs_e0=pair(c, 'E0'), vs_ma=pair(c, 'MA_HALF'),
                             sharpe_vs_e0=pair(c, 'E0', 'train_sharpe', 1.0), sharpe_vs_ma=pair(c, 'MA_HALF', 'train_sharpe', 1.0),
                             y1618_vs_static=pair(c, st_, 'y1618'), y1921_vs_static=pair(c, st_, 'y1921'))
res['summary']['E0'].update(vs_cur=pair('E0', 'CUR'))
res['summary']['MA_HALF'].update(vs_cur=pair('MA_HALF', 'CUR'))

# ---- T0-K7（N06-1）：主跑，對 STATIC 貢獻最大的一段 off 期間改成 w＝1
K7 = {}
main_key = '100萬|+0'
for c in L.CELLS:
    st_ = L.STATIC_OF[c]
    lc = np.log(MAINNAV[c]).diff(); ls = np.log(MAINNAV[st_]).diff()
    dd_ = (lc - ls).reindex(idx).to_numpy()
    eps = OFFINFO[c]['eps']
    if not eps:
        K7[c] = dict(n_episodes=0, pass_=False, note='沒有 off 段'); continue
    contrib = [float(np.nansum(dd_[a:b + 1])) for a, b in eps]
    j = int(np.argmax(contrib)); a, b = eps[j]
    wmod = MX.w_of(c).copy(); wmod[a:b + 1] = 1.0
    mixk = L.build_mix_open(P, wmod, RF, cm=L.cost_mult('strict'))
    keep = (id(P.E50), id(P.E50O), id(P.E50O_raw), id(P.E50C_raw))
    nav, lg, _ = L.sim(P, S0MAIN, UT, mixk, cap=1e6)
    assert L.restored_ok(P, keep)
    dk = (stlib.cagr(nav, TA, TB) - M[st_][main_key]['train']) * 100
    K7[c] = dict(n_episodes=len(eps), best_episode=[str(idx[a].date()), str(idx[b].date())], best_len=int(b - a + 1), best_contrib_logdiff=contrib[j],
                 main_vs_static_pp=float((M[c][main_key]['train'] - M[st_][main_key]['train']) * 100), k7_vs_static_pp=float(dk), pass_=bool(dk > 0))
    del nav, lg, mixk
res['T0_K7'] = K7

# ---- 關卡（第六節）
GATES = {}
for c in L.CELLS:
    sm = res['summary'][c]
    g_mech = bool(sm['vs_static']['median'] >= 1.0 and sm['vs_static']['n_ge025'] >= 14 * NP / 20)
    g_cur = bool(sm['vs_cur']['median'] >= 1.0 and sm['vs_cur']['n_ge025'] >= 14 * NP / 20)
    dd_c, dd_e = M[c][main_key]['train_dd'], M['E0'][main_key]['train_dd']
    g_e0 = bool(sm['sharpe_vs_e0']['npos'] >= 14 * NP / 20 and dd_c >= dd_e)
    g_ma = bool(sm['vs_ma']['median'] >= 0.0 and sm['sharpe_vs_ma']['median'] >= 0.0)
    g_k7 = bool(K7[c]['pass_'])
    g_off = bool(OFFINFO[c]['n_episodes'] >= 2 and OFFINFO[c]['off_days'] >= 20)
    GATES[c] = dict(T0_MECH=g_mech, T0_CUR=g_cur, T0_E0=g_e0, T0_MA=g_ma, T0_K7=g_k7, T0_OFF=g_off, main_dd=dd_c, main_dd_E0=dd_e)
    GATES[c]['ALL'] = bool(g_mech and g_cur and g_e0 and g_ma and g_k7 and g_off)
res['gates'] = GATES
CELLS = list(L.CELLS)
passed = [c for c in CELLS if GATES[c]['ALL']]
order = sorted(CELLS, key=lambda c: (res['summary'][c]['vs_static']['median'], res['summary'][c]['vs_static']['n_ge025'], -CELLS.index(c)), reverse=True)
frozen = None
if passed:
    frozen = sorted(passed, key=lambda c: (res['summary'][c]['vs_static']['median'], res['summary'][c]['vs_static']['n_ge025'], -CELLS.index(c)), reverse=True)[0]
tvol = None
if frozen:
    rmain = np.log(MAINNAV[frozen].loc[TA:TB]).diff().dropna()
    tvol = float(rmain.std(ddof=1) * np.sqrt(252))
res['selection'] = dict(order_by_mech=order, passed=passed, frozen=frozen, BENCH01_TARGET_VOL=tvol)

# ---- 另報（第八節；只限訓練窗）。乾跑（假水位）只跑 a、c（測程式路徑）；b、e 用真實訊號，乾跑一律不算（PREREG K7）。
#      每項獨立 try：另報出錯不影響已算好的關卡與凍結（只記錯誤名稱）。
ex = {}

def _ex_b():
    # b 訊號統計（訓練窗）
    b = {}
    for c in L.CELLS:
        w = MX.w_of(c); mix = MX.get(c)
        lens = [e[1] - e[0] + 1 for e in OFFINFO[c]['eps']]
        wt = w[trm]
        b[c] = dict(n_switch=int((np.diff(w[trm]) != 0).sum()), off_share=float((wt < 1).mean()), ep_len_median=float(np.median(lens)) if lens else None,
                    ep_len_max=int(max(lens)) if lens else 0, ep_len_le3_share=float(np.mean(np.array(lens) <= 3)) if lens else None,
                    transfer_sum=float(mix['tr_days'][trm].sum()), transfer_cost_sum_pct=float(mix['cost_days'][trm].sum() * 100),
                    same_state_as_MA200B=float((ONS[c][trm] == MA_ON[trm]).mean()))
    for i, c1 in enumerate(L.CELLS):
        for c2 in L.CELLS[i + 1:]:
            b[f'{c1}~{c2}_same_state'] = float((ONS[c1][trm] == ONS[c2][trm]).mean())
    ex['b_signal_train'] = b


def _ex_e():
    # e 與 S121 第三方檔的狀態一致比例（只比訊號）
    try:
        tp = pd.read_csv(L.S121_PCR)
        dcol = [x for x in tp.columns if 'date' in x.lower()][0]
        vcol = [x for x in tp.columns if x != dcol][0]
        z = pd.Series(tp[vcol].astype(float).to_numpy(), index=pd.to_datetime(tp[dcol])).sort_index()
        on3, have3 = L.state_from(z)
        on1, have1 = ST['S_OI']
        com = on3.index.intersection(on1.index)
        both = com[have3.loc[com].to_numpy() & have1.loc[com].to_numpy()]
        ex['e_S121_thirdparty'] = dict(sha256=sha(L.S121_PCR), value_col=vcol, n_common=len(com), n_both_have_state=len(both),
                                       same_state_share=float((on3.loc[both].to_numpy() == on1.loc[both].to_numpy()).mean()))
    except Exception as e:  # noqa: BLE001
        ex['e_S121_thirdparty'] = f'資料不足：{type(e).__name__}'


def _ex_a():
    # a 對 E0：主跑訓練窗內兩段大跌（2018Q4、2020 上半）段內報酬、回撤
    seg = {'2018Q4': ('2018-10-01', '2018-12-31'), '2020H1': ('2020-01-01', '2020-06-30')}
    a_ = {}
    for c in ('E0', 'CUR', 'MA_HALF') + L.CELLS + tuple(L.STATIC_OF[x] for x in L.CELLS):
        n = MAINNAV[c]
        a_[c] = {k: dict(ret=float(n.loc[lastb(s0):e0].iloc[-1] / n.loc[lastb(s0)] - 1), maxdd=stlib.maxdd(n, lastb(s0), e0)) for k, (s0, e0) in seg.items()}
    ex['a_segments_main'] = a_


def _ex_cy():
    # c 逐年（主跑）
    yrs = {}
    for c in ('E0', 'CUR', 'MA_HALF') + L.CELLS + tuple(L.STATIC_OF[x] for x in L.CELLS):
        n = MAINNAV[c]
        yy = {}
        for y in range(2016, 2022):
            a0 = n.index[0] if y == 2016 else lastb(f'{y}-01-01')
            yy[str(y)] = float(n.loc[:f'{y}-12-31'].iloc[-1] / n.loc[a0] - 1)
        yrs[c] = yy
    ex['c_yearly_main'] = yrs


def _ex_cx2():
    # c 成本 ×2（主跑；格與各自 STATIC）
    x2 = {}
    for c in L.CELLS:
        out = {}
        for cc in (c, L.STATIC_OF[c]):
            keep = (id(P.E50), id(P.E50O), id(P.E50O_raw), id(P.E50C_raw))
            nav, lg, _ = L.sim(P, S0MAIN, UT, MX.get(cc, 'strict_x2'), cap=1e6, cost='strict_x2')
            assert L.restored_ok(P, keep)
            out[cc] = stlib.cagr(nav, TA, TB); del nav, lg
        x2[c] = dict(vs_static_pp=float((out[c] - out[L.STATIC_OF[c]]) * 100))
    ex['c_cost_x2_main'] = x2


for _fn in ((_ex_a, _ex_cy, _ex_cx2) if DRY else (_ex_b, _ex_e, _ex_a, _ex_cy, _ex_cx2)):
    try:
        _fn()
    except Exception as _e:  # noqa: BLE001
        ex[_fn.__name__ + '_error'] = f'{type(_e).__name__}: {_e}'[:200]
if not DRY:
    ex['d_base_vs_parking'] = '資料不足（引擎不分別記錄設計底倉與停泊的 0050 金額）'
    ex['f_institutional_appendix'] = '未計算：整題結案或驗證期跑完後才算；本次只到訓練期'
res['extra'] = ex

res['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), finished_taipei=pd.Timestamp.now(tz='Asia/Taipei').strftime('%Y-%m-%d %H:%M:%S'))
(OUT / 'results_train.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
if DRY:
    print('DRY 檢查', json.dumps(dict(n_paths=NP, cells=list(M), all_finite=bool(all(np.isfinite(v) for c in M for k in keys for v in M[c][k].values())),
                                     wbar_keys=list(WBAR), k7_keys=list(K7), gates_keys=list(GATES), has_extra='extra' in res,
                                     main_nav_last_date=str(max(n.index[-1] for n in MAINNAV.values()).date()), file=str(OUT / 'results_train.json')), ensure_ascii=False))
else:
    for c in RUN:
        print(c, json.dumps(res['summary'][c], ensure_ascii=False), flush=True)
    print('K7', json.dumps(K7, ensure_ascii=False))
    print('關卡', json.dumps(GATES, ensure_ascii=False))
    print('選擇', json.dumps(res['selection'], ensure_ascii=False))
    gl = lambda c: '、'.join(f"{k}={'過' if GATES[c][k] else '不過'}" for k in ('T0_MECH', 'T0_CUR', 'T0_E0', 'T0_MA', 'T0_K7', 'T0_OFF'))
    sm = res['summary']
    lines = ['N06 訓練期結果與凍結（2016-02～2021-12；PREREG 第六節）',
             f'寫入時間 {datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}',
             f'PREREG_sha256 {PSHA}',
             f'results_train.json sha256 {sha(OUT / "results_train.json")}',
             f'FROZEN_CELL {frozen if frozen else "無"}',
             f'PASSED_CELLS {"、".join(passed) if passed else "無"}']
    for c in L.CELLS:
        lines.append(f'{c}：{gl(c)}；對 STATIC 中位數 {sm[c]["vs_static"]["median"]:+.2f}pp（≥+0.25pp {sm[c]["vs_static"]["n_ge025"]}/{NP}）；'
                     f'對 CUR {sm[c]["vs_cur"]["median"]:+.2f}pp（{sm[c]["vs_cur"]["n_ge025"]}/{NP}）；對 E0 年化 {sm[c]["vs_e0"]["median"]:+.2f}pp、Sharpe 差>0 {sm[c]["sharpe_vs_e0"]["npos"]}/{NP}；'
                     f'對 MA_HALF {sm[c]["vs_ma"]["median"]:+.2f}pp（Sharpe 差中位數 {sm[c]["sharpe_vs_ma"]["median"]:+.3f}）；K7 {K7[c].get("k7_vs_static_pp", float("nan")):+.2f}pp')
    for c in L.CELLS:
        lines.append(f'WBAR_TRAIN_{L.STATIC_OF[c]} {WBAR[L.STATIC_OF[c]]!r}')
    lines += [f'BENCH01_TARGET_VOL {tvol!r}' + ('（凍結格主跑 100 萬、位移 0，訓練窗日對數報酬 std×√252）' if tvol else '（無凍結格）'),
              f'RF_LAST_MONTH {RF_LAST}', f'MAIN_CANDIDATE {L.MAIN_CANDIDATE}',
              '判定：' + ('有格全過訓練關卡，停在此處，驗證期須總監核准後才跑。' if frozen else '沒有任何格全過訓練關卡 → 整題結案「不通過」，驗證期不跑（PREREG 第六節、D-229 ①）。')]
    txt = _fz.rstrip('\n') + '\n\n==== TRAIN_RESULT ====\n' + '\n'.join(lines) + '\n'
    (H / 'FROZEN.txt').write_text(txt)
    (H / 'FROZEN.sha256').write_text(f'{hashlib.sha256(txt.encode()).hexdigest()}  FROZEN.txt\n')
    print(txt)
print(res['meta'])
