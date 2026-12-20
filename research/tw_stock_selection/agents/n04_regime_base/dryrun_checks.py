#!/usr/bin/env python3
"""N04 乾跑驗收 K1～K4（PREREG 第九節）。不印任何報酬：只印布林值、筆數、相對差。輸出 scratchpad/n04/dry/dryrun_checks.json。
K1  w≡1 的替換路徑（Mixer 'E0'）＝不替換的 E0：淨值、交易逐位相同，且 2019 起年化、全期年化、回撤、筆數與 s140lib.TARGET 逐位相同（只印是否相同）。
K1b 一般公式算 w≡1 的混合指數（不走 identity 捷徑）對原 E50、E50O 相對差 < 1e-12。
K2  替換機制傳入「0050 原陣列、成本不換」→ 淨值與交易逐位等於 K1；再傳入「原陣列＋成本縮放開但 f≡1」也逐位相同；例外中途離開也還原。
K2u 成本縮放單元檢查：f＝0、0.5 時引擎看到的 0050 半跳動滑價＝cm×f×0.0002、ETF 稅＝0.001×f；真實價格時與原函式相同。
K3  亂數 w（seed 204）替換期間重算 SURGE 名單，與替換前逐月相同；亂數 w 跑一次完整模擬（不印報酬），確認解碼路徑有被呼叫、跑完還原。
K4  TAIEX 訊號 25 筆切換事件（日期、方向）與 LONG-TIMING results.json 逐筆相同；off_frac（照 LONG-TIMING 寫法，在其基底日曆上算）相對差 < 1e-12。
另檢：訓練窗內有 off 期間（第十節）；各格調整次數（只來自訊號）。python3 -I -B dryrun_checks.py"""
import sys, json, time, resource
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import n04lib as L
from n04lib import s10lib, stlib, COSTS

t_all = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
OUT = L.SCR / 'dry'; OUT.mkdir(parents=True, exist_ok=True)
R = {}

# ---- K4（不需面板）
tdates, tstate = L.taiex_state()
k4 = L.lt_events_check(tdates, tstate)
k4['pass'] = bool(k4['identical'] and k4['n_ours'] == 25 and k4['n_long_timing'] == 25 and k4['off_frac_reldiff'] < 1e-12 and k4['start_state_on'] == k4['start_state_on_lt'])
R['K4'] = k4
print('K4', json.dumps(k4, ensure_ascii=False), flush=True)

P, UA, UT, RT = L.load()
print('載入', f'{time.time()-t_all:.0f}s', rss(), 'MB', flush=True)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
D0, DE = P.IDX[P.t0], P.IDX[-1]
TA, TB, D19 = lastb('2016-02-01'), lastb('2022-01-01'), lastb('2019-01-01')
ON = L.target_on(P.IDX, tdates, tstate)
RF, RF_LAST = L.rf_daily(P.IDX)
R['cost_mult'] = {k: L.cost_mult(k) for k in ('strict', 'strict_x2')}
R['rf_last_month'] = RF_LAST
idx = pd.DatetimeIndex(P.IDX)
trm = (idx > TA) & (idx <= TB); vam = idx > TB
R['signal_only'] = dict(off_days_train=int((~ON[trm]).sum()), off_days_valid=int((~ON[vam]).sum()), train_days=int(trm.sum()), valid_days=int(vam.sum()),
                        n_switch_panel_from_t0=int((np.diff(ON[P.t0:].astype(int)) != 0).sum()))
R['signal_only']['train_has_off'] = R['signal_only']['off_days_train'] > 0
KEEP = (id(P.E50), id(P.E50O), id(P.E50O_raw), id(P.E50C_raw))
E50_0, E50O_0 = np.array(P.E50, float).copy(), np.array(P.E50O, float).copy()


def same(a, b):
    na, la = a[0], a[1]; nb, lb = b[0], b[1]
    return bool(np.array_equal(na.to_numpy(), nb.to_numpy(), equal_nan=True) and la.equals(lb))


def tnums(nav, lg):
    return dict(since2019=stlib.cagr(nav, D19, DE), full=stlib.cagr(nav, D0, DE), maxdd=stlib.maxdd(nav, D0, DE),
                n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))


# ---- K1
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
base = L.B.sim(P, S0, UT)
MX = L.Mixer(P, ON, RF)
mixE = MX.get('E0')
k1run = L.sim(P, S0, UT, mixE)
tn = tnums(base[0], base[1])
R['K1'] = dict(identity_path=bool(mixE['identity']), nav_trades_identical=same(base, k1run),
               target_identical={k: bool(tn[k] == L.TARGET[k]) for k in L.TARGET}, restored=L.restored_ok(P, KEEP))
R['K1']['pass'] = bool(R['K1']['identity_path'] and R['K1']['nav_trades_identical'] and all(R['K1']['target_identical'].values()) and R['K1']['restored'])
print('K1', json.dumps(R['K1'], ensure_ascii=False), flush=True)
del k1run

# ---- K1b
mg = L.build_mix(P, np.ones(P.T), RF, force_general=True)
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

# ---- K2u（成本縮放單元檢查）
u = {}
for f in (0.0, 0.5, 0.25):
    enc = L.ENC * (1.0 + f)
    with L.swapped(P, dict(identity=False, E50=P.E50, E50O=P.E50O, f_open=np.full(P.T, f)), scale_costs=True):
        tk = stlib.etf_tick(enc)
        for cm in (1.0, 2.0):
            sl50 = 0.5 * cm * tk / enc
            tax = s10lib.TAX_ETF * cm
            u[f'f{f}|cm{cm}'] = dict(slip_ok=bool(abs(sl50 - cm * f * 0.0002) < 1e-15), tax_ok=bool(abs(tax - 0.001 * f * cm) < 1e-15))
        tk_real = stlib.etf_tick(150.0); tax_real = s10lib.TAX_ETF * 1.0
        u[f'f{f}|real_price'] = dict(tick_ok=bool(tk_real == L.ORIG_TICK(150.0)), tax_ok=bool(tax_real == 0.001))
R['K2u'] = dict(cases=u, restored=L.restored_ok(P, KEEP))
R['K2u']['pass'] = bool(R['K2u']['restored'] and all(all(v.values()) for v in u.values()))
print('K2u', json.dumps(R['K2u']['pass']), flush=True)

# ---- K3（亂數 w）
wr = L.dry_random_w(P.IDX, 204)
mixR = L.build_mix(P, wr, RF)
L._Cur.n_enc = 0
with L.swapped(P, mixR):
    S0r = s10lib.make_signal_s10(P, UT, RT, shift=0)
    inside_n_enc_before = L._Cur.n_enc
same_sig = bool(np.array_equal(S0['sig'], S0r['sig']) and np.array_equal(S0['rank'], S0r['rank'], equal_nan=True) and np.array_equal(S0['X'], S0r['X'])
                and [x['month'] for x in S0['info']] == [x['month'] for x in S0r['info']] and np.array_equal(S0['sigrows'], S0r['sigrows']))
months = sorted({x['month'] for x in S0['info']})
L._Cur.n_enc = 0
navr, lgr, str_ = L.sim(P, S0, UT, mixR)
n_enc_run = L._Cur.n_enc
R['K3'] = dict(signal_identical_all_months=same_sig, n_signal_months=len(months), random_w_run_finite=bool(np.isfinite(navr.to_numpy()[P.t0:]).all()),
               random_w_n_trades=int(len(lgr)), base_n_trades=int(len(base[1])), decode_calls_in_run=int(n_enc_run), restored=L.restored_ok(P, KEEP),
               random_w_n_adj=int(mixR['n_adj']), random_w_months_by_value={str(v): int(n) for v, n in zip(*np.unique(wr[P.t0:], return_counts=True))})
R['K3']['pass'] = bool(same_sig and R['K3']['random_w_run_finite'] and n_enc_run > 0 and R['K3']['restored'])
print('K3', json.dumps(R['K3'], ensure_ascii=False), flush=True)
del navr, lgr, str_

# ---- 各格混合指數的結構（只來自訊號；不印報酬）
st = {}
for c in L.CELLS:
    w = MX.w_of(c)
    m = MX.get(c)
    st[c] = dict(n_adj=int(m['n_adj']), wbar_train=L.window_mean_w(P.IDX, w, TA, TB), wbar_valid=L.window_mean_w(P.IDX, w, TB, DE), finite=bool(np.isfinite(m['E50'][P.t0:]).all() and np.isfinite(m['E50O'][P.t0:]).all()))
R['cells_structure'] = st
R['all_pass'] = bool(all(R[k]['pass'] for k in ('K1', 'K1b', 'K2', 'K2u', 'K3', 'K4')) and R['signal_only']['train_has_off'])
R['meta'] = dict(runtime_s=round(time.time() - t_all, 1), maxrss_mb=rss(), finished_taipei=pd.Timestamp.now(tz='Asia/Taipei').strftime('%Y-%m-%d %H:%M:%S'))
(OUT / 'dryrun_checks.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str))
print('cells', json.dumps(st, ensure_ascii=False))
print('ALL_PASS', R['all_pass'], R['meta'])
