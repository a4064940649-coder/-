#!/usr/bin/env python3
"""MON-07 監控員自己的測試（不同於 verify_longtool.py）。python3 -I -B mon_tests.py → mon_tests.json（只寫 monitor/ 內）。
T1 exit 掛勾：第 t 天收盤回 True → t+1 開盤賣；抽 3 筆用原始檔（raw/pre2015、raw/tsd_extra/daily）核對開盤價。
T2 偷看未來的 selector（訊號日之後 20 日報酬排名）：工具不會阻止，結果明顯異常。
T3 size 掛勾回傳超過可用現金：看現金會不會變負、買進如何處理。
T4 帳戶／進場／出場掛勾 ctx 欄位的時間點（v50、B、eq、nav_hist、p['v']）。
T5 進場掛勾回傳已持有或重複股票（工具有沒有擋）。
T6 狀態殘留：同一程序跑各種掛勾後再跑原版，逐日淨值逐位相同。
T7 report(bench='base') 對 rule／shift 的處理。"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd

OUTD = Path(__file__).resolve().parent
TOOL = OUTD.parent
RAW = TOOL.parent.parent / 'raw'
sys.path.insert(0, str(TOOL))
import longtool as T  # noqa: E402

OUT = {}
t_start = time.time()


def same(a, b):
    n = np.array_equal(a.nav.to_numpy(), b.nav.to_numpy())
    d = all(np.array_equal(a.daily[c].to_numpy(float), b.daily[c].to_numpy(float), equal_nan=True) for c in ('navO', 'stockfrac', 'B', 'npos'))
    tr = a.trades.shape == b.trades.shape and all((a.trades[c].astype(str).to_numpy() == b.trades[c].astype(str).to_numpy()).all() for c in a.trades.columns if c != 'score')
    return bool(n and d and tr)


def cg(nav):
    return float(T.K.cagr(nav, nav.index[0], nav.index[-1]))


def mdd(nav):
    return float((nav / nav.cummax() - 1).min())


P, U = T.panel()
base = T.run()
OUT['base'] = dict(final=float(base.nav.iloc[-1]), cagr_cal=cg(base.nav), maxdd=mdd(base.nav), n_trades=len(base.trades), n_buy=base.stats['n_buy'])
print('base', OUT['base'], flush=True)

# ---------------------------------------------------------------- T1 exit 掛勾：持有滿 5 個交易日的非訊號日收盤回 True
TRIG = {}
CTXCHK = dict(n=0, v_vs_close_maxrel=0.0, navhist_len_bad=0, ret_chain_maxdiff=0.0)
LASTV = {}


def ex5(c):
    p = c.p
    CTXCHK['n'] += 1
    if len(c.nav_hist) != c.t - P.t0:
        CTXCHK['navhist_len_bad'] += 1
    # p['v'] 應是「今天收盤」市值：與上一次（前一天收盤）相比，比值＝1＋R[t, j]（R＝今天收盤報酬）
    key = (c.j, p['e'])
    if key in LASTV and LASTV[key][0] == c.t - 1:
        CTXCHK['ret_chain_maxdiff'] = max(CTXCHK['ret_chain_maxdiff'], abs(p['v'] / LASTV[key][1] - (1 + P.R[c.t, c.j])))
    LASTV[key] = (c.t, p['v'])
    if (not c.is_sig) and c.t - p['e'] == 5:
        TRIG[key] = c.t
        return True
    return False


r1 = T.run(exit=ex5)
tj = r1.trades_j
hk = tj[tj['why'] == 'hook'].copy()
hk['trig'] = [TRIG[(int(a), int(b))] for a, b in zip(hk['j'], hk['ent_t'])]
hk['lag'] = hk['exit_t'] - hk['trig']
lag_counts = hk['lag'].value_counts().sort_index().to_dict()
# 順延的（lag>1）要是 t+1 開盤跌停或無開盤
defer_ok = True
for x in hk[hk['lag'] > 1].itertuples():
    for tt in range(int(x.trig) + 1, int(x.exit_t)):
        o = P.O[tt, int(x.j)]
        if np.isfinite(o) and o > 0 and o > P.LIMDN[tt, int(x.j)] + 1e-9:
            defer_ok = False
# 抽 3 筆（2015 前 1 筆、2015 後 2 筆），用原始檔核對 t+1 開盤價
pre_raw = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close'])
lag1 = hk[hk['lag'] == 1]
pick = pd.concat([lag1[lag1['exit_date'] < pd.Timestamp('2015-01-01')].iloc[[7]],
                  lag1[(lag1['exit_date'] >= pd.Timestamp('2018-01-01')) & (lag1['exit_date'] < pd.Timestamp('2020-01-01'))].iloc[[3]],
                  lag1[lag1['exit_date'] >= pd.Timestamp('2023-01-01')].iloc[[5]]])
samples = []
for x in pick.itertuples():
    d = pd.Timestamp(x.exit_date); code = str(x.code); j = int(x.j)
    if d < pd.Timestamp('2015-06-01'):
        rr = pre_raw[(pre_raw['date'] == str(d.date())) & (pre_raw['code'] == code)]
        src = 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz'
    else:
        fp = RAW / 'tsd_extra' / 'daily' / str(d.year) / f'{d.year}-{d.month:02d}.parquet'
        q = pd.read_parquet(fp, columns=['date', 'code', 'open', 'close'])
        rr = q[(q['date'].astype(str) == str(d.date())) & (q['code'].astype(str) == code)]
        src = str(fp.relative_to(RAW.parent))
    raw_open = float(rr['open'].iloc[0]) if len(rr) else None
    trig_d = P.IDX[int(x.trig)]
    samples.append(dict(code=code, trigger_date=str(trig_d.date()), exit_date=str(d.date()), trading_days_between=int(x.exit_t - x.trig),
                        panel_open=float(P.O[int(x.exit_t), j]), raw_open=raw_open, raw_source=src, open_equal=(raw_open is not None and abs(raw_open - float(P.O[int(x.exit_t), j])) < 1e-9),
                        shares=int(x.shares), proceeds=float(x.proceeds), proceeds_per_share=float(x.proceeds / x.shares),
                        proceeds_over_raw_open=(float(x.proceeds / x.shares / raw_open) if raw_open else None),
                        panel_close_trigger_day=float(P.C[int(x.trig), j])))
OUT['T1_exit_hook'] = dict(n_hook_sells=int(len(hk)), lag_counts={int(k): int(v) for k, v in lag_counts.items()}, all_lag_ge1=bool((hk['lag'] >= 1).all()),
                           deferred_only_when_limdn_or_noopen=defer_ok, samples=samples, ctx_check=CTXCHK,
                           note='proceeds_over_raw_open＜1 是賣出滑價＋手續費＋證交稅（約 0.3%～0.6%）；股數×開盤價為成交基準。')
print('T1', json.dumps(OUT['T1_exit_hook'], ensure_ascii=False, default=str)[:1500], flush=True)
del r1, tj, hk

# ---------------------------------------------------------------- T2 偷看未來的 selector
def cheat(c):
    k = c.k
    if k + 21 >= P.T:
        return None
    fwd = P.G[k + 21] / P.G[k + 1] - 1                       # 執行日之後 20 個交易日的還原報酬（未來資料）
    ok = np.flatnonzero(c.eligible & np.isfinite(fwd))
    return list(ok[np.argsort(-fwd[ok], kind='stable')][:10])


r2 = T.run(selector=cheat)
yr = r2.nav.resample('YE').last().pct_change().dropna()
OUT['T2_cheat_selector'] = dict(ran_without_error=True, cagr_cal=cg(r2.nav), maxdd=mdd(r2.nav), final=float(r2.nav.iloc[-1]), cagr_base=cg(base.nav),
                                n_trades=len(r2.trades), worst_year=float(yr.min()), n_years_negative=int((yr < 0).sum()),
                                win_rate=float((r2.trades['ret'] > 0).mean()), win_rate_base=float((base.trades['ret'] > 0).mean()))
print('T2', OUT['T2_cheat_selector'], flush=True)
del r2

# ---------------------------------------------------------------- T3 size 掛勾超過可用現金
CASHMIN = dict(open=np.inf, close=np.inf)


def acc_cash(c):
    CASHMIN['open'] = min(CASHMIN['open'], c.cash)
    return None


def ex_cash(c):
    CASHMIN['close'] = min(CASHMIN['close'], c.cash)
    return False


T3 = {}
for name, fn in (('x5_eq', lambda c: 5.0 * c.eq), ('1e12', lambda c: 1e12), ('sv_all', lambda c: c.sv), ('avail_plus_1', lambda c: c.cash + c.v50 + 1.0)):
    CASHMIN.update(open=np.inf, close=np.inf)
    r = T.run(size=fn, account=acc_cash, exit=ex_cash)
    T3[name] = dict(n_buy=r.stats['n_buy'], n_trades=len(r.trades), blk_min=r.stats['blk_min'], shrunk=r.stats['shrunk'], skip_cash=r.stats['skip_cash'],
                    blk_nocash=r.stats['blk_nocash'], blk_lot=r.stats['blk_lot'], min_cash_open=float(CASHMIN['open']), min_cash_close=float(CASHMIN['close']),
                    stockfrac_max=float(r.daily['stockfrac'].max()), stockfrac_mean=float(r.daily['stockfrac'].mean()), cagr_cal=cg(r.nav), maxdd=mdd(r.nav))
    print('T3', name, T3[name], flush=True)
    del r
CASHMIN.update(open=np.inf, close=np.inf)
r = T.run(account=acc_cash, exit=ex_cash)
T3['baseline_with_probes'] = dict(min_cash_open=float(CASHMIN['open']), min_cash_close=float(CASHMIN['close']), same_as_base=same(r, base))
for name, fn in (('negative', lambda c: -1e6), ('nan', lambda c: float('nan'))):
    try:
        r = T.run(size=fn)
        T3[name] = dict(error=None, n_buy=r.stats['n_buy'], n_trades=len(r.trades))
    except Exception as e:
        T3[name] = dict(error=f'{type(e).__name__}: {e}')
    print('T3', name, T3[name], flush=True)
OUT['T3_size_over_cash'] = T3

# ---------------------------------------------------------------- T4 ctx 欄位時間點
REC = dict(acc={}, close={})


def acc_rec(c):
    REC['acc'][c.t] = (c.v50, c.B, c.cash, sum(p['v'] for p in c.pos.values()), float(c.navO_today), len(c.nav_hist))
    return None


def ex_rec(c):
    REC['close'][c.t] = (c.v50, c.B)
    return False


r = T.run(account=acc_rec, exit=ex_rec)
assert same(r, base)
cut = int(np.searchsorted(P.IDX.values, np.datetime64('2015-06-01')))
rows = []
for t, (v50o, Bo, cash_o, posv, navO, nh) in REC['acc'].items():
    if t - 1 in REC['close'] and REC['close'][t - 1][0] > 1e3:
        v50c = REC['close'][t - 1][0]
        rows.append((t, v50o / v50c, P.E50O[t] / P.E50[t - 1], P.E50[t] / P.E50[t - 1], nh == t - P.t0))
df = pd.DataFrame(rows, columns=['t', 'ratio', 'open_ret', 'close_ret', 'navhist_ok'])
cut2 = int(np.searchsorted(P.IDX.values, np.datetime64('2015-01-05')))   # 0050 真開盤價從 2015-01-05 起才有（probe_deferred.py）
pre = df[df['t'] < cut2]; post = df[df['t'] >= cut2]
OUT['T4_ctx_timing'] = dict(
    account_nav_hist_ends_prev_close=bool(df['navhist_ok'].all()),
    account_v50_ratio_before_20150105_vs_today_close_ret_maxdiff=float((pre['ratio'] - pre['close_ret']).abs().max()),
    account_v50_ratio_before_20150105_vs_today_close_ret_n=int(len(pre)),
    account_v50_ratio_before_20150105_eq1_share=float((pre['ratio'] - 1).abs().lt(1e-12).mean()),
    account_v50_ratio_from_20150105_vs_today_open_ret_maxdiff=float((post['ratio'] - post['open_ret']).abs().max()),
    account_v50_ratio_from_20150105_eq1_share=float((post['ratio'] - 1).abs().lt(1e-12).mean()),
    E50O_eq_E50_before_20150105_share=float(np.mean(np.abs(P.E50O[P.t0:cut2] - P.E50[P.t0:cut2]) < 1e-12)),
    note='帳戶掛勾 ctx.v50（及 ctx.B）＝前一天收盤值×今天 0050 開盤÷前收；2015-01-05 前 0050 開盤＝收盤 → 等於今天收盤報酬（偷看）；2015-01-05 起含今天開盤。')
print('T4', OUT['T4_ctx_timing'], flush=True)

# 偷看的可利用性：2015 前用 ctx.v50 推出「今天 0050 收盤報酬」，跌 >1.5% 的日子開盤清股（只是示範前視可被利用）
PREV = {}


def acc_cheat(c):
    out = None
    if c.t < cut2 and c.t - 1 in PREV and PREV[c.t - 1] > 1e3 and c.v50 > 1e3:
        if c.v50 / PREV[c.t - 1] - 1 < -0.015 and c.pos:
            out = {'flag': 'all', 'why': 'peek'}
    return out


def ex_prev(c):
    PREV[c.t] = c.v50
    return False


r = T.run(account=acc_cheat, exit=ex_prev)
nb = base.nav.loc[:'2014-12-31']; nc = r.nav.loc[:'2014-12-31']
peek = r.trades[r.trades['why'] == 'peek']
# 被 peek 賣掉的那天，個股當天開盤→收盤的平均報酬（若前視有用，應明顯為負）
oc = [P.C[int(x.exit_t), P.ci[str(x.code)]] / P.O[int(x.exit_t), P.ci[str(x.code)]] - 1 for x in peek.itertuples()]
OUT['T4b_account_peek_exploit'] = dict(n_peek_sells=int(len(peek)), mean_open_to_close_on_sell_day=float(np.mean(oc)) if oc else None,
                                       cagr_cal_2008_2014_cheat=cg(nc), cagr_cal_2008_2014_base=cg(nb))
print('T4b', OUT['T4b_account_peek_exploit'], flush=True)
del r

# ---------------------------------------------------------------- T5 進場掛勾回傳已持有／重複的股票
T5 = {}
for name, fn in (('add_held', lambda c: list(c.order) + [j for j in c.pos if j not in c.order]),
                 ('duplicate_first', lambda c: list(c.order) + list(c.order[:1]))):
    try:
        r = T.run(entry=fn)
        T5[name] = dict(error=None, n_buy=r.stats['n_buy'], n_trades_logged=len(r.trades), lost_positions=int(r.stats['n_buy'] - len(r.trades)),
                        base_n_buy=base.stats['n_buy'], base_n_trades=len(base.trades), cagr_cal=cg(r.nav), final=float(r.nav.iloc[-1]))
    except Exception as e:
        T5[name] = dict(error=f'{type(e).__name__}: {e}')
    print('T5', name, T5[name], flush=True)
OUT['T5_entry_invalid'] = T5

# ---------------------------------------------------------------- T7 report bench='base'
rm = T.run(rule='MASK')
NT = 4249
rep = T.report(rm, n_trials=NT)
rs = T.run(shift=2)
rep2 = T.report(rs, n_trials=NT)
OUT['T7_report_base'] = dict(mask_no_hooks_vs_base_full_CAGR_pp=float(rep['vs_bench']['seg']['全期']['CAGR_pp']),
                             shift2_no_hooks_vs_base_full_CAGR_pp=float(rep2['vs_bench']['seg']['全期']['CAGR_pp']),
                             note="bench='base' 只依 version／cost／capital 取原版，rule／shift／sat_w／div／idle 等都用預設；無掛勾的 MASK 或 shift=2 也會顯示非 0 差。")
print('T7', OUT['T7_report_base'], flush=True)
del rm, rs

# ---------------------------------------------------------------- T6 狀態殘留：跑過上面全部掛勾（含 v2、MASK、shift）之後再跑原版
T.run(version='v2', exit=ex5, size=lambda c: 0.5 * c.u, account=lambda c: {'idle': 'cash'})
again = T.run()
v2b = T.run(version='v2')
ref_pub = pd.read_csv(T.V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)['V_BRIDGE']
OUT['T6_no_residue'] = dict(v3_base_after_all_hooks_bitwise_same=same(again, base),
                            v3_vs_published_maxabs_rounded2=float((again.nav.round(2) - ref_pub).abs().max()),
                            v2_final=float(v2b.nav.iloc[-1]), v3_engine_sha=again.meta['engine_sha'], maxrss_mb=T.rss_mb())
print('T6', OUT['T6_no_residue'], flush=True)

OUT['runtime_s'] = round(time.time() - t_start, 1)
(OUTD / 'mon_tests.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
print('done', OUT['runtime_s'], 's', T.rss_mb(), 'MB')
