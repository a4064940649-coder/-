#!/usr/bin/env python3
"""LONG-S30 主程式（只跑一次）。python3 -I -B run_long_s30.py
results.json 已存在就拒跑。啟動先核對 PREREG.txt／PREREG.sha256、PREREG 第八節引用檔 sha256、CODE.sha256。
先做驗收 A0～A3（不過就停），再跑：5 種口徑（v3 嚴、v3 ×2、v2 嚴、v3 MASK、v3 嚴＋成交值股池）× CUR／R_LOWB × 20 條路徑，
加上每種口徑的 V3／T3 禁買壓力測試（兩段 × 20 條 × 2 格）。輸出 results.json、nav_main.csv.gz、nav_paths_v3.csv.gz。"""
import sys, json, hashlib, time, resource, gc, pickle
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
AG = HERE.parent


def gate():
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：run 只跑一次'
    assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與 PREREG.sha256 不符'
    txt = (HERE / 'PREREG.txt').read_text(encoding='utf-8')
    for f in ('long_tool/longtool.py', 'long_tool/README.txt', 'long_base_v3/longlib.py', 'long_base_v3/base_daily_v3.csv.gz', 's10_exit_details/s10lib.py',
              's30_defensive_base/PREREG.json', 's30_defensive_base/FROZEN.json', 's30_defensive_base/s30lib.py', 's30_defensive_base/results.json',
              'o_lc_sector_rotation_pit/data/shares_full.parquet'):
        assert sha(AG / f) in txt, f'引用檔 sha256 不符：{f}'
    assert sha(HERE / 'longs30lib.py') in txt, 'longs30lib.py sha256 與 PREREG 不符'
    for line in (HERE / 'CODE.sha256').read_text().splitlines():
        h, f = line.split()
        assert sha(HERE / f) == h, f'程式已改：{f}'


gate()
import longs30lib as X                                          # noqa: E402
T, LB, K = X.T, X.LB, X.K
t00 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
N_TRIALS = 4270 + 10 + 10 + 2
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6); SHIFTS = (0, 1, 2, 3)
MAIN = '100萬|+0'
TRAIN, VALID = '訓練_2008-01～2018-12', '驗證_2019-01～2026-10'
SEGS = list(X.SEGJ)
BEARS_TR = ('2008', '2011', '2015', '2018'); BEARS_VA = ('2020上半', '2022', '2024-07～2025-04')
P, U = T.panel()
WARN = {}


def note_warn(r):
    for k, v in r.hook_warning_counts.items():
        WARN[k] = WARN.get(k, 0) + int(v)


# ---------------------------------------------------------------- 驗收
ACC = {}
for (ver, cost), fn in {('v3', 'strict'): 'v3', ('v3', 'x2'): 'v3_x2', ('v2', 'strict'): 'v2'}.items():
    b = LB.load_base(ver, cost)['navC']
    r = X.run(None, version=ver, cost=cost); note_warn(r)
    d = (r.nav.round(2) - b.round(2)).abs()
    ACC[f'A0_{fn}'] = dict(n_days=int(len(d)), n_diff_cent=int((d > 0).sum()), max_abs_raw=float((r.nav - b).abs().max()), same_index=bool(r.nav.index.equals(b.index)))
    assert ACC[f'A0_{fn}']['n_diff_cent'] == 0 and ACC[f'A0_{fn}']['same_index'], f'A0 不過：{fn}'
    if fn == 'v3':
        r0 = r
    else:
        del r
cp = dict(E50=P.E50.copy(), E50O=P.E50O.copy(), E50O_raw=P.E50O_raw.copy(), E50C_raw=P.E50C_raw.copy(), sb=None)
r1 = X.run(cp); note_warn(r1)
cp2 = dict(cp, sb=X.SB_BASKET, tax=X.TAX_STK)
r1b = X.run(cp2); note_warn(r1b)
r1c = X.run(None); note_warn(r1c)
r2 = X.run(None, selector=X.make_identity_selector()); note_warn(r2)
ACC['A1'] = dict(copy_nav_bitwise=bool(np.array_equal(r1.nav.values, r0.nav.values)), copy_trades=bool(r1.trades.equals(r0.trades)),
                 cost_swap_changes=bool(not np.array_equal(r1b.nav.values, r0.nav.values)),
                 restored=bool(T._G['TAX_ETF'] == X.TAX_ETF0 and X.stlib.etf_tick(30.0) == 0.01 and X.stlib.etf_tick(60.0) == 0.05),
                 after_restore_bitwise=bool(np.array_equal(r1c.nav.values, r0.nav.values)))
ACC['A2'] = dict(identity_selector_bitwise=bool(np.array_equal(r2.nav.values, r0.nav.values)), trades=bool(r2.trades.equals(r0.trades)))
assert all(ACC['A1'].values()) and all(ACC['A2'].values()), f'A1／A2 不過：{ACC}'
del r0, r1, r1b, r1c, r2; gc.collect()

H, HINFO, FR = X.holdings(P, 'mcap')
H2, HINFO2, _ = X.holdings(P, 'amt')
IDX_S = X.basket_index(P, H, FR, 1.0)
IDX_X2 = X.basket_index(P, H, FR, 2.0)
IDX_A = X.basket_index(P, H2, FR, 1.0)
ACC['A3'] = dict(n_form=len(FR), min_hold=int(min(len(v) for v in H.values())), min_hold_amt=int(min(len(v) for v in H2.values())),
                 idx_finite=bool(np.isfinite(IDX_S['Dc'][P.t0:]).all() and np.isfinite(IDX_X2['Dc'][P.t0:]).all() and np.isfinite(IDX_A['Dc'][P.t0:]).all()))
assert ACC['A3']['min_hold'] == 30 and ACC['A3']['min_hold_amt'] == 30 and ACC['A3']['idx_finite'] and ACC['A3']['n_form'] == 76, f'A3 不過：{ACC["A3"]}'
print('驗收通過', json.dumps(ACC, ensure_ascii=False), f'{time.time() - t00:.0f}s', rss(), 'MB', flush=True)

B_S, B_X2, B_A = X.swap_arrays(P, IDX_S), X.swap_arrays(P, IDX_X2), X.swap_arrays(P, IDX_A)
CONFIGS = {'v3_strict': (dict(version='v3', cost='strict', rule='B2'), B_S),
           'v3_x2': (dict(version='v3', cost='x2', rule='B2'), B_X2),
           'v2_strict': (dict(version='v2', cost='strict', rule='B2'), B_S),
           'v3_MASK': (dict(version='v3', cost='strict', rule='MASK'), B_S),
           'v3_strict_AMT': (dict(version='v3', cost='strict', rule='B2'), B_A)}

# ---------------------------------------------------------------- 主迴圈
R = {}; NAV_MAIN = {}; NAV_PATHS = {}; MAINRES = {}
for cf, (ckw, BL) in CONFIGS.items():
    R[cf] = {}
    for cell, B in (('CUR', None), ('LOWB', BL)):
        if cf == 'v3_strict_AMT' and cell == 'CUR':
            R[cf]['CUR'] = R['v3_strict']['CUR']; NAV_MAIN[f'{cf}|CUR'] = NAV_MAIN['v3_strict|CUR']; MAINRES[(cf, 'CUR')] = MAINRES[('v3_strict', 'CUR')]
            continue
        o = dict(paths={}, path_info={})
        for s in SHIFTS:
            for cap in CAPS:
                key = f'{int(cap / 1e4)}萬|+{s}'
                r = X.run(B, shift=s, capital=cap, **ckw); note_warn(r)
                o['paths'][key] = X.seg_metrics(r.nav)
                o['path_info'][key] = dict(n_trades=int(len(r.trades)), n_closed=int((r.trades['why'] != 'open_end').sum()), hook_warnings=dict(r.hook_warning_counts),
                                           avg_stockfrac=float(np.nanmean(r.daily['stockfrac'].to_numpy())))
                if cf == 'v3_strict':
                    NAV_PATHS[f'{cell}|{key}'] = r.nav
                if key == MAIN:
                    NAV_MAIN[f'{cf}|{cell}'] = r.nav
                    MAINRES[(cf, cell)] = SimpleRes = dict(trades_j=r.trades_j, meta=r.meta, stats=r.stats)
                del r; gc.collect()
        R[cf][cell] = o
        print(cf, cell, f'{time.time() - t00:.0f}s', rss(), 'MB', flush=True)

# ---------------------------------------------------------------- V3／T3：禁買最賺 5 筆
class _R:
    def __init__(self, d):
        self.trades_j = d['trades_j']


BAN = {}
for cf, (ckw, BL) in CONFIGS.items():
    BAN[cf] = {}
    for seg, (a, b) in ((TRAIN, ('2008-01', '2018-12')), (VALID, ('2019-01', '2026-10'))):
        bc, topc = X.ban_windows(_R(MAINRES[(cf, 'CUR')]), a, b)
        bl, topl = X.ban_windows(_R(MAINRES[(cf, 'LOWB')]), a, b)
        blk = {}
        for dct in (bc, bl):
            for j, v in dct.items():
                blk.setdefault(j, []).extend(v)
        out = dict(top_CUR=topc, top_LOWB=topl, union={str(P.COLS[j]): [[str(P.IDX[x].date()), str(P.IDX[y].date())] for x, y in v] for j, v in blk.items()},
                   paths={'CUR': {}, 'LOWB': {}})
        for s in SHIFTS:
            for cap in CAPS:
                key = f'{int(cap / 1e4)}萬|+{s}'
                for cell, B in (('CUR', None), ('LOWB', BL)):
                    r = X.run(B, shift=s, capital=cap, selector=X.make_ban_selector(blk), **ckw); note_warn(r)
                    w = LB.window(r.nav, a, b)
                    out['paths'][cell][key] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'])
                    del r
        gc.collect()
        BAN[cf][seg] = out
    print('禁買', cf, f'{time.time() - t00:.0f}s', rss(), 'MB', flush=True)

_TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s30'); _TMP.mkdir(parents=True, exist_ok=True)
with open(_TMP / 'loop.pkl', 'wb') as fh:
    pickle.dump(dict(R=R, BAN=BAN, NAV_MAIN=NAV_MAIN, NAV_PATHS=NAV_PATHS, WARN=WARN, ACC=ACC), fh)


# ---------------------------------------------------------------- 判定
med = lambda v: float(np.median(v))


def judge(cf):
    cur, low = R[cf]['CUR']['paths'], R[cf]['LOWB']['paths']
    keys = list(cur)
    out = {}
    for seg in SEGS:
        dd = [(low[k][seg]['maxDD'] - cur[k][seg]['maxDD']) * 100 for k in keys]
        dc = [(low[k][seg]['CAGR'] - cur[k][seg]['CAGR']) * 100 for k in keys]
        dcc = [(low[k][seg]['CAGR_cal'] - cur[k][seg]['CAGR_cal']) * 100 for k in keys]
        dsh = [low[k][seg]['sharpe'] - cur[k][seg]['sharpe'] for k in keys]
        dca = [low[k][seg]['calmar'] - cur[k][seg]['calmar'] for k in keys]
        out[seg] = dict(dd_median=med(dd), dd_min=float(min(dd)), dd_max=float(max(dd)), n_dd_ge05=int(sum(x >= 0.5 for x in dd)),
                        dc_median=med(dc), dc_min=float(min(dc)), dc_max=float(max(dc)), n_dc_pos=int(sum(x > 0 for x in dc)), dc_cal_median=med(dcc),
                        dsharpe_median=med(dsh), n_dsharpe_pos=int(sum(x > 0 for x in dsh)), dcalmar_median=med(dca), n_dcalmar_pos=int(sum(x > 0 for x in dca)),
                        cur_cagr_median=med([cur[k][seg]['CAGR'] for k in keys]), low_cagr_median=med([low[k][seg]['CAGR'] for k in keys]),
                        cur_dd_median=med([cur[k][seg]['maxDD'] for k in keys]), low_dd_median=med([low[k][seg]['maxDD'] for k in keys]))
    bears = {}
    for bk in BEARS_TR + BEARS_VA:
        x = [(low[k]['bears'][bk] - cur[k]['bears'][bk]) * 100 for k in keys]
        bears[bk] = dict(median=med(x), n_pos=int(sum(v > 0 for v in x)), min=float(min(x)), max=float(max(x)),
                         cur_median=med([cur[k]['bears'][bk] for k in keys]), low_median=med([low[k]['bears'][bk] for k in keys]))
    ban = {}
    for seg in (TRAIN, VALID):
        bp = BAN[cf][seg]['paths']
        x = [(bp['LOWB'][k]['CAGR'] - bp['CUR'][k]['CAGR']) * 100 for k in keys]
        ban[seg] = dict(dc_median=med(x), n_pos=int(sum(v > 0 for v in x)), min=float(min(x)), max=float(max(x)))
    tr, va = out[TRAIN], out[VALID]
    T1 = tr['n_dd_ge05'] >= 15; T2 = tr['dc_median'] >= -1.0; T3 = ban[TRAIN]['dc_median'] >= -2.0; T4 = all(bears[b]['median'] >= 0.5 for b in BEARS_TR)
    V1 = va['n_dd_ge05'] >= 15; V2 = va['dc_median'] >= -2.0; V3 = ban[VALID]['dc_median'] >= -2.0; V4 = all(bears[b]['median'] >= 0.5 for b in BEARS_VA)
    tr_ok, va_ok = T1 and T2 and T3 and T4, V1 and V2 and V3 and V4
    if tr_ok and va_ok:
        verdict = '長期通過：R_LOWB 可列後續候選（照原規定需另立題，不直接換）'
    elif tr_ok:
        verdict = '長期不通過（只在訓練段成立）'
    elif va_ok:
        verdict = '長期不通過（只在驗證段成立）'
    else:
        verdict = '長期不通過'
    return dict(seg=out, bears=bears, ban=ban, tests=dict(T1=T1, T2=T2, T3=T3, T4=T4, V1=V1, V2=V2, V3=V3, V4=V4,
                                                         T4_each={b: bears[b]['median'] >= 0.5 for b in BEARS_TR}, V4_each={b: bears[b]['median'] >= 0.5 for b in BEARS_VA}),
                train_ok=tr_ok, valid_ok=va_ok, verdict=verdict)


JUDGE = {cf: judge(cf) for cf in CONFIGS}

# ---------------------------------------------------------------- 主跑成績單、空頭表、β、組合單獨
e50 = T.bench_nav(1e6)
REP = {}
for cf in CONFIGS:
    cur = NAV_MAIN[f'{cf}|CUR']; low = NAV_MAIN[f'{cf}|LOWB']
    REP[cf] = dict(LOWB=LB.report(low, N_TRIALS, bench=cur), CUR=LB.report(cur, N_TRIALS, bench=e50))
REP_E50 = LB.report(e50, N_TRIALS)


def capm_block(n):
    o = {'全期': X.capm_beta(n, e50)}
    for k, (a, b) in X.SEGJ.items():
        if k == '全期':
            continue
        o[k] = X.capm_beta(n, e50, pd.Period(a, 'M').to_timestamp(), pd.Period(b, 'M').to_timestamp(how='end'))
    return o


CAPM = {nm: capm_block(NAV_MAIN[f'v3_strict|{c}']) for nm, c in (('CUR', 'CUR'), ('LOWB', 'LOWB'))}
CAPM['LOWB_AMT'] = capm_block(NAV_MAIN['v3_strict_AMT|LOWB'])


def basket_desc(D, name):
    s = pd.Series(D['Dc'], index=P.IDX).loc[P.IDX[P.t0]:]
    s = s / s.iloc[0] * 1e6
    seg = {k: {m: v for m, v in LB.window(s, a, b).items() if m in ('CAGR', 'CAGR_cal', 'maxDD', 'vol', 'sharpe')} for k, (a, b) in X.SEGJ.items()}
    tdf = pd.DataFrame(D['turns'][1:])
    tdf['year'] = tdf['date'].str[:4]
    o16 = s.loc['2016-01-29':]
    orig = dict(cagr_cal=float(K.cagr(o16, o16.index[0], o16.index[-1])), maxdd=float((o16 / o16.cummax() - 1).min()),
                vol=float(o16.pct_change().std() * np.sqrt(252)), beta=X.capm_beta(o16, e50)['beta'], seg2022=float((s.loc['2022'] / s.loc['2022'].cummax() - 1).min()))
    return dict(name=name, seg=seg, bears={k: v['mdd'] for k, v in LB.bears(s).items()}, capm=capm_block(s), yearly=LB.yearly(s),
                turnover_mean=float(tdf['turnover'].mean()), cost_per_year=tdf.groupby('year')['cost'].sum().to_dict(), cost_mean_per_rebal=float(tdf['cost'].mean()),
                orig_window_2016_01_29=orig), s


BDESC = {}; BSER = {}
for nm, D in (('LOWB', IDX_S), ('LOWB_x2cost', IDX_X2), ('LOWB_AMT', IDX_A)):
    BDESC[nm], BSER[nm] = basket_desc(D, nm)
E50SEG = {k: {m: v for m, v in LB.window(e50, a, b).items() if m in ('CAGR', 'CAGR_cal', 'maxDD', 'vol', 'sharpe')} for k, (a, b) in X.SEGJ.items()}
o16 = e50.loc['2016-01-29':]
E50ORIG = dict(cagr_cal=float(K.cagr(o16, o16.index[0], o16.index[-1])), maxdd=float((o16 / o16.cummax() - 1).min()), vol=float(o16.pct_change().std() * np.sqrt(252)))

S139A = dict(src='任務給定（long_base_v3/s139_on_v3.json 的 S139 A v3）', CAGR='24.03%', maxDD='-36.64%',
             bears={'2008': -36.64, '2011': -22.95, '2015': -14.95, '2018': -21.73, '2020上半': -23.37, '2022': -20.28, '2024-07～2025-04': -24.78})
BEAR_TABLE = dict(CUR_v3=REP['v3_strict']['CUR']['bears'], R_LOWB_v3=REP['v3_strict']['LOWB']['bears'], R_LOWB_AMT_v3=REP['v3_strict_AMT']['LOWB']['bears'],
                  e0050=REP_E50['bears'], LOWB_basket=BDESC['LOWB']['bears'], S139A_v3=S139A)

res = dict(topic='LONG-S30：S30 低 β 底倉（R_LOWB）2008-01～2026-10 長期重跑', prereg_sha256=sha(HERE / 'PREREG.txt'),
           code_sha256={f: sha(HERE / f) for f in ('longs30lib.py', 'run_long_s30.py')}, n_trials=N_TRIALS,
           n_trials_note='4,270（trial_ledger 最後列 LONG-S57）＋LONG-S8 預留 10＋LONG-S38 預留 10＋本題 2 格（R_LOWB 主格、R_LOWB_AMT 股池敏感度）',
           acceptance=ACC, verdict_main=JUDGE['v3_strict']['verdict'], judge=JUDGE, reports=REP, report_e0050=REP_E50, bear_table=BEAR_TABLE, capm=CAPM,
           basket=BDESC, e0050_seg=E50SEG, e0050_orig_window=E50ORIG, holdings_info=dict(mcap=HINFO, amt=HINFO2),
           holdings_codes={str(P.IDX[t].date()): ' '.join(P.COLS[H[t]]) for t, _ in FR},
           paths={cf: {c: R[cf][c]['paths'] for c in R[cf]} for cf in R}, path_info={cf: {c: R[cf][c]['path_info'] for c in R[cf]} for cf in R},
           ban={cf: {seg: {k: v for k, v in BAN[cf][seg].items()} for seg in BAN[cf]} for cf in BAN},
           main_stats={f'{a}|{b}': v['stats'] for (a, b), v in MAINRES.items()},
           hook_warning_counts_total=WARN, runtime_s=round(time.time() - t00), maxrss_mb=rss())


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Series):
        return clean(o.to_dict())
    return o


nm = pd.DataFrame({k: v for k, v in NAV_MAIN.items() if not k.startswith('v3_strict_AMT|CUR')})
nm['LOWB_basket_v3cost'] = BSER['LOWB']; nm['LOWB_basket_x2cost'] = BSER['LOWB_x2cost']; nm['LOWB_AMT_basket'] = BSER['LOWB_AMT']
nm.index.name = 'date'
nm.round(4).to_csv(HERE / 'nav_main.csv.gz', compression='gzip')
npth = pd.DataFrame(NAV_PATHS); npth.index.name = 'date'
npth.round(4).to_csv(HERE / 'nav_paths_v3.csv.gz', compression='gzip')
(HERE / 'results.json').write_text(json.dumps(clean(res), ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print('完成', JUDGE['v3_strict']['verdict'], f'{time.time() - t00:.0f}s', rss(), 'MB', flush=True)
