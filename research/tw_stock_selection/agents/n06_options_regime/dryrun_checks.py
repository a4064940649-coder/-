#!/usr/bin/env python3
"""N06 乾跑驗收 K1～K6（PREREG 第九節）。不印任何報酬：只印布林值、筆數、相對差、訊號面計數（只限訓練窗以前）。
輸出 scratchpad/n06/dry/dryrun_checks.json。不計算任何 2022-01 以後的報酬統計（模擬為全期連續，但只比逐位相同與否）。
K1  w≡1（Mixer 'E0'）＝不替換的 E0：淨值、交易逐位相同，且 2019 起、全期、回撤、筆數與 s140lib.TARGET 逐位相同（只記是否相同）。
K1b 開盤版一般公式算 w≡1 的混合指數（不走 identity）對原 E50、E50O 相對差 < 1e-12、調整 0 次。
K2  替換機制傳入「0050 原陣列、成本不換」與「原陣列＋成本縮放開但 f≡1」→ 淨值與交易逐位等於 K1；例外中途離開也還原（n04lib.swapped）。
K2o 開盤版公式單元檢查：w 只在一天由 1→0.5，再一天 0.5→1；切換日的開盤成本、收盤混合、f_open 與手算相同（相對差 < 1e-12）；
    0<w<1 期間每月第一個交易日開盤拉回、非月初不拉回。
K3  亂數 w（seed 206）替換期間 SURGE 名單逐月相同；亂數 w 跑一次完整模擬（不印報酬），確認解碼路徑有被呼叫、跑完還原。
K4  MA_HALF：D_MA200B 25 筆切換事件與 LONG-TIMING 逐筆相同（n04lib.lt_events_check）。
K5  時點：每個面板日 t 用到的公布日 < t；把最後一個公布日的值改亂數，之前所有狀態不變；把 2018-06-15 起的值改亂數，面板日 ≤ 2018-06-15 的目標不變。
K6  PCR 未平倉量＝TXO 一般時段未沖銷量加總（或扣一組到期代碼）2,916／2,916；一般時段成交量在 2017-05-15 以前＝PCR 檔成交量（全部相等；連同之後盤後量為 0 的日子合計 578 日＝FEASIBILITY）。
另檢：訊號暖機在 2016-01-29 前完成（第十節）；訓練窗 off 天數與段數（只來自訊號，T0-OFF 用）。python3 -I -B dryrun_checks.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import n06lib as L
from n06lib import s10lib, stlib, N4

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
OUT = L.DRYDIR; OUT.mkdir(parents=True, exist_ok=True)
R = {}

# ---- 資料與訊號（不需面板）
DF = L.read_options()
R['K6'] = dict(n_dates=len(DF), oi_explained=int(DF['oi_reg_minus_exp_ok'].sum()))
pre = DF.index <= pd.Timestamp('2017-05-15')
R['K6']['vol_pre_n'] = int(pre.sum())
R['K6']['vol_pre_equal'] = int(((DF['put_vol_reg'] == DF['put_vol_all']) & (DF['call_vol_reg'] == DF['call_vol_all']))[pre].sum())
R['K6']['vol_post_equal'] = int(((DF['put_vol_reg'] == DF['put_vol_all']) & (DF['call_vol_reg'] == DF['call_vol_all']))[~pre].sum())
eqv = (DF['put_vol_reg'] == DF['put_vol_all']) & (DF['call_vol_reg'] == DF['call_vol_all'])
R['K6']['vol_post_equal_dates'] = [str(d.date()) for d in DF.index[eqv & ~pre]]   # 這些日子盤後時段成交量為 0（PCR＝一般＋盤後 2,916 日全等）
R['K6']['note'] = 'FEASIBILITY 的 578＝2017-05-15 以前 573 日＋之後盤後成交量為 0 的 5 日；K6 要求 2017-05-15 以前全部相等'
R['K6']['pass'] = bool(R['K6']['n_dates'] == 2916 and R['K6']['oi_explained'] == 2916 and R['K6']['vol_pre_equal'] == R['K6']['vol_pre_n'] > 0
                       and R['K6']['vol_pre_equal'] + R['K6']['vol_post_equal'] == 578)
print('K6', json.dumps(R['K6'], ensure_ascii=False), flush=True)
ST = L.signal_states(DF)
RS = L.raw_series(DF)
warm = {}
for k, (on, have) in ST.items():
    fd = have[have].index[0]
    warm[k] = dict(first_state_date=str(fd.date()), before_20160129=bool(fd < pd.Timestamp('2016-01-29')), n_obs_before=int((DF.index < fd).sum()))
R['warmup'] = warm
print('warmup', json.dumps(warm, ensure_ascii=False), flush=True)

# ---- K4（不需面板）
tdates, tstate = N4.taiex_state()
k4 = N4.lt_events_check(tdates, tstate)
k4['pass'] = bool(k4['identical'] and k4['n_ours'] == 25 and k4['n_long_timing'] == 25 and k4['off_frac_reldiff'] < 1e-12 and k4['start_state_on'] == k4['start_state_on_lt'])
R['K4'] = k4
print('K4', k4['pass'], flush=True)

P, UA, UT, RT = L.load()
print('載入', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
idx = pd.DatetimeIndex(P.IDX)
trm = (idx > TA) & (idx <= TB)
RF, RF_LAST = L.rf_daily(P.IDX)
ONS, POS = {}, {}
for c in L.CELLS:
    on, have = ST[L.SIG_OF[c]]
    ONS[c], POS[c] = L.panel_target(P.IDX, on.index, on.to_numpy())
MA_ON = N4.target_on(P.IDX, tdates, tstate)

# ---- K5（時點）
pdates = DF.index.values
k5 = {}
for c in L.CELLS:
    pos = POS[c]
    ok_strict = bool(np.all(pdates[pos[pos >= 0]] < idx.values[pos >= 0]))
    sname = L.SIG_OF[c]
    z = RS[sname].copy()
    z.iloc[-1] = np.random.default_rng(206).normal() * 1e3
    on2, _ = L.state_from(z)
    base_on = ST[sname][0]
    same_before_last = bool(np.array_equal(on2.to_numpy()[:-1], base_on.to_numpy()[:-1]))
    z = RS[sname].copy()
    cut = pd.Timestamp('2018-06-15')
    m = z.index >= cut
    z[m] = np.random.default_rng(207).normal(size=int(m.sum())) * 1e3
    on3, _ = L.state_from(z)
    tgt3, _ = L.panel_target(P.IDX, on3.index, on3.to_numpy())
    pm = idx <= cut
    same_panel = bool(np.array_equal(tgt3[pm], ONS[c][pm]))
    k5[c] = dict(used_date_strictly_before=ok_strict, last_value_random_prior_states_same=same_before_last, panel_targets_upto_cut_same=same_panel)
R['K5'] = dict(cells=k5, pass_=bool(all(all(v.values()) for v in k5.values())))
print('K5', json.dumps(R['K5'], ensure_ascii=False), flush=True)

KEEP = (id(P.E50), id(P.E50O), id(P.E50O_raw), id(P.E50C_raw))
E50_0, E50O_0 = np.array(P.E50, float).copy(), np.array(P.E50O, float).copy()
D0, DE, D19 = P.IDX[P.t0], P.IDX[-1], lastb('2019-01-01')


def same(a, b):
    return bool(np.array_equal(a[0].to_numpy(), b[0].to_numpy(), equal_nan=True) and a[1].equals(b[1]))


# ---- K1
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
base = L.B.sim(P, S0, UT)
MX = L.Mixer(P, ONS, RF, MA_ON)
mixE = MX.get('E0')
k1run = L.sim(P, S0, UT, mixE)
nav, lg = base[0], base[1]
tn = dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE),
          n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
R['K1'] = dict(identity_path=bool(mixE['identity']), nav_trades_identical=same(base, k1run),
               target_identical={k: bool(tn[k] == L.TARGET[k]) for k in L.TARGET}, restored=L.restored_ok(P, KEEP))
R['K1']['pass'] = bool(R['K1']['identity_path'] and R['K1']['nav_trades_identical'] and all(R['K1']['target_identical'].values()) and R['K1']['restored'])
print('K1', json.dumps(R['K1'], ensure_ascii=False), flush=True)
del k1run, tn, nav, lg

# ---- K1b
mg = L.build_mix_open(P, np.ones(P.T), RF, force_general=True)
sl = slice(P.t0, P.T)
R['K1b'] = dict(max_rel_E50=float(np.nanmax(np.abs(mg['E50'][sl] / E50_0[sl] - 1))), max_rel_E50O=float(np.nanmax(np.abs(mg['E50O'][sl] / E50O_0[sl] - 1))),
                n_adj=int(mg['n_adj']), f_open_all_one=bool(np.all(mg['f_open'] == 1.0)))
R['K1b']['pass'] = bool(R['K1b']['max_rel_E50'] < 1e-12 and R['K1b']['max_rel_E50O'] < 1e-12 and R['K1b']['n_adj'] == 0)
print('K1b', json.dumps(R['K1b'], ensure_ascii=False), flush=True)

# ---- K2
mixO = dict(identity=False, E50=P.E50, E50O=P.E50O, f_open=np.ones(P.T))
with L.swapped(P, mixO, scale_costs=False):
    k2a = L.B.sim(P, S0, UT)
ra = L.restored_ok(P, KEEP)
with L.swapped(P, mixO, scale_costs=True):
    k2b = L.B.sim(P, S0, UT)
rb = L.restored_ok(P, KEEP)
exc_restored = False
try:
    with L.swapped(P, dict(identity=False, E50=mg['E50'], E50O=mg['E50O'], f_open=np.full(P.T, 0.5)), scale_costs=True):
        raise RuntimeError('test')
except RuntimeError:
    exc_restored = L.restored_ok(P, KEEP)
R['K2'] = dict(arrays_only_identical=same(base, k2a), arrays_plus_costswap_f1_identical=same(base, k2b), restored_a=ra, restored_b=rb, restored_after_exception=exc_restored)
R['K2']['pass'] = bool(all(R['K2'].values()))
print('K2', json.dumps(R['K2'], ensure_ascii=False), flush=True)
del k2a, k2b

# ---- K2o（開盤版公式手算；只用 2016 年的日子，與報酬判讀無關：只比相對差）
E, EO, RO = E50_0, E50O_0, np.asarray(P.E50O_raw, float)
mf = L.month_first_mask(P.IDX)
i1 = int(np.searchsorted(idx.values, np.datetime64('2016-03-10')))
i2 = int(np.searchsorted(idx.values, np.datetime64('2016-05-18')))
w = np.ones(P.T); w[i1:i2] = 0.5
mx = L.build_mix_open(P, w, RF, cm=1.0)
M, MO = mx['E50'], mx['E50O']
rel = lambda a, b: abs(a / b - 1)
# 切換日 i1：前一日 f＝1
mo = M[i1 - 1] * EO[i1] / E[i1 - 1]
c = 0.5 * (L.FEE0 + 0.5 * L.ORIG_TICK(RO[i1]) / RO[i1] + L.TAX0)
mo_adj = mo * (1 - c)
m_close = mo_adj * (0.5 * E[i1] / EO[i1] + 0.5 * (1 + RF[i1]))
chk = dict(switch_off_open=rel(MO[i1], mo_adj) < 1e-12, switch_off_close=rel(M[i1], m_close) < 1e-12, f_open_switch=bool(mx['f_open'][i1] == 0.5),
           f_open_prev=bool(mx['f_open'][i1 - 1] == 1.0))
# 期間內：月初拉回、非月初不拉回
mfirst = [t for t in range(i1 + 1, i2) if mf[t]]
mnot = [t for t in range(i1 + 1, i2) if not mf[t]]
chk['monthfirst_adjusted'] = bool(all(mx['adj_days'][t] for t in mfirst)) and len(mfirst) >= 2
chk['nonfirst_not_adjusted'] = bool(not any(mx['adj_days'][t] for t in mnot))
chk['monthfirst_f_open_half'] = bool(all(mx['f_open'][t] == 0.5 for t in mfirst))
# 回到 1：開盤前占比 f（前一日收盤漂移後），移轉 1−f_o，買 0050 方向不收稅
t = i2
# 重建 i2−1 的收盤占比：從 i2−1 的開盤 g 推
g_prev = mx['f_open'][t - 1]
fd = MO[t - 1] * g_prev * E[t - 1] / EO[t - 1] / M[t - 1]
go = EO[t] / E[t - 1]
mo = M[t - 1] * (fd * go + (1 - fd)); fo = M[t - 1] * fd * go / mo
c2 = (1 - fo) * (L.FEE0 + 0.5 * L.ORIG_TICK(RO[t]) / RO[t])
chk['switch_on_open'] = rel(MO[t], mo * (1 - c2)) < 1e-12
chk['switch_on_close'] = rel(M[t], MO[t] * E[t] / EO[t]) < 1e-12
chk['after_on_identity_ratio'] = bool(all(rel(M[k] / M[k - 1], E[k] / E[k - 1]) < 1e-12 for k in range(i2 + 1, i2 + 30)))
chk = {k: bool(v) for k, v in chk.items()}
R['K2o'] = dict(checks=chk, n_adj=int(mx['n_adj']), pass_=bool(all(chk.values())))
print('K2o', json.dumps(R['K2o'], ensure_ascii=False), flush=True)
del mx, M, MO

# ---- K3（亂數 w）
wr = L.dry_random_w(P.IDX, 206)
mixR = L.build_mix_open(P, wr, RF)
N4._Cur.n_enc = 0
with L.swapped(P, mixR):
    S0r = s10lib.make_signal_s10(P, UT, RT, shift=0)
same_sig = bool(np.array_equal(S0['sig'], S0r['sig']) and np.array_equal(S0['rank'], S0r['rank'], equal_nan=True) and np.array_equal(S0['X'], S0r['X'])
                and [x['month'] for x in S0['info']] == [x['month'] for x in S0r['info']] and np.array_equal(S0['sigrows'], S0r['sigrows']))
N4._Cur.n_enc = 0
navr, lgr, str_ = L.sim(P, S0, UT, mixR)
R['K3'] = dict(signal_identical_all_months=same_sig, n_signal_months=len({x['month'] for x in S0['info']}), random_w_run_finite=bool(np.isfinite(navr.to_numpy()[P.t0:]).all()),
               decode_calls_in_run=int(N4._Cur.n_enc), restored=L.restored_ok(P, KEEP), random_w_n_adj=int(mixR['n_adj']))
R['K3']['pass'] = bool(same_sig and R['K3']['random_w_run_finite'] and R['K3']['decode_calls_in_run'] > 0 and R['K3']['restored'])
print('K3', json.dumps(R['K3'], ensure_ascii=False), flush=True)
del navr, lgr, str_

# ---- 訊號面（只限訓練窗；不涉報酬）
sig = {}
for c in L.CELLS:
    wc = L.w_of_on(ONS[c])
    offm = (wc < 1.0) & trm
    eps = L.episodes(offm)
    sig[c] = dict(off_days_train=int(offm.sum()), n_episodes_train=len(eps), t0_off_ok=bool(len(eps) >= 2 and offm.sum() >= 20))
R['signal_only_train'] = sig
print('signal', json.dumps(sig, ensure_ascii=False), flush=True)
R['all_pass'] = bool(all(R[k]['pass'] for k in ('K1', 'K1b', 'K2', 'K3', 'K4', 'K6')) and R['K2o']['pass_'] and R['K5']['pass_']
                     and all(v['before_20160129'] for v in warm.values()))
R['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), finished_taipei=pd.Timestamp.now(tz='Asia/Taipei').strftime('%Y-%m-%d %H:%M:%S'))
(OUT / 'dryrun_checks.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str))
print('ALL_PASS', R['all_pass'], R['meta'])
