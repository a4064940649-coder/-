#!/usr/bin/env python3
"""LONG-S57 主程式（只跑一次）。python3 -I -B run_long_s57.py
results.json 已存在就拒跑。啟動先核對 PREREG.txt／PREREG.sha256、PREREG 第八節引用檔 sha256、CODE.sha256。
輸出：results.json、nav_main.csv.gz（四種口徑 × 7 格主跑＋0050）、nav_paths_v3.csv.gz（主口徑 7 格 × 20 條路徑）。"""
import sys, json, hashlib, time, resource, gc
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
    for f in ('long_tool/longtool.py', 'long_tool/README.txt', 'long_base_v3/longlib.py', 's10_exit_details/s10lib.py', 's57_intramonth_exit/SPEC.json',
              's57_intramonth_exit/PREREG.json', 's57_intramonth_exit/results.json', 's57_intramonth_exit/run.py'):
        assert sha(AG / f) in txt, f'引用檔 sha256 不符：{f}'
    for f in ('longs57lib.py', 'verify_orig.json'):
        assert sha(HERE / f) in txt, f'sha256 不符：{f}'
    for line in (HERE / 'CODE.sha256').read_text().splitlines():
        h, f = line.split()
        assert sha(HERE / f) == h, f'程式已改：{f}'


gate()
import longs57lib as X                                          # noqa: E402
T, LB = X.T, X.LB
t00 = time.time()
N_TRIALS = 4251 + 10 + 10 + 5
CONFIGS = {'v3_strict': dict(version='v3', cost='strict', rule='B2'), 'v3_x2': dict(version='v3', cost='x2', rule='B2'),
           'v2_strict': dict(version='v2', cost='strict', rule='B2'), 'v3_MASK': dict(version='v3', cost='strict', rule='MASK')}
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6); SHIFTS = (0, 1, 2, 3)
SEGJ = ['訓練_2008-01～2018-12', '驗證_2019-01～2026-10', '2008-01～2015-06', '2015-07～2018-12', '全期', 'origstyle']
P, U = T.panel()
M = X.mats()
SEG4 = {'2018': ('2018-01-01', '2018-12-31'), '2020-03': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07~2025-04': ('2024-07-01', '2025-04-30')}


def origstyle_2015(n):
    """長期連續帳戶切出 2015-07 起，用原 S57 指標（2019 起日曆天年化、2015-07-01 起 MDD、Calmar、四段空頭）。"""
    D19 = n.index[n.index < pd.Timestamp('2019-01-01')][-1]
    s = n.loc[D19:]; y = (s.index[-1] - s.index[0]).days / 365.25; c19 = float((s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1)
    f = n.loc['2015-07-01':]; md = float((f / f.cummax() - 1).min())
    return dict(since2019=c19, maxdd_from_2015_07=md, calmar=c19 / abs(md),
                seg_dd={k: float((n.loc[a:b] / n.loc[a:b].cummax() - 1).min()) for k, (a, b) in SEG4.items()})


R = {}
NAV_MAIN = {}; NAV_PATHS = {}
WARN_TOTAL = {}
for cf, ckw in CONFIGS.items():
    R[cf] = {}
    for c in X.CELLS:
        o = dict(paths={}, path_trades={})
        for s in SHIFTS:
            for cap in CAPS:
                key = f'{int(cap / 1e4)}萬|+{s}'
                r = T.run(shift=s, capital=cap, **ckw, **X.make_hooks(c))
                n = r.nav
                ts = X.trade_stats(r)
                for k, v in r.hook_warning_counts.items():
                    WARN_TOTAL[k] = WARN_TOTAL.get(k, 0) + int(v)
                o['paths'][key] = X.seg_metrics(n)
                o['path_trades'][key] = dict(n_mid=ts['n_mid'], n_closed=ts['n_closed'], avg_hold=ts['avg_hold_closed'], n_hook_warnings=ts['n_hook_warnings'])
                if cf == 'v3_strict':
                    NAV_PATHS[f'{c}|{key}'] = n
                if key == '100萬|+0':
                    NAV_MAIN[f'{cf}|{c}'] = n
                    rep = T.report(r, n_trials=N_TRIALS, bench='base')
                    o['main'] = dict(report=rep, trades=ts, post_sell=X.post_sell(r, P), origstyle_2015=origstyle_2015(n), meta=r.meta)
                del r; gc.collect()
        R[cf][c] = o
        print(cf, c, f'{time.time() - t00:.0f}s', flush=True)

# ---- 迴圈結果先存 scratchpad（後處理若當掉，只修後處理、從這裡接續，不重跑回測；有發生會寫進 FINDINGS）
import pickle
_TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s57'); _TMP.mkdir(parents=True, exist_ok=True)
pickle.dump(dict(R=R, NAV_MAIN=NAV_MAIN, NAV_PATHS=NAV_PATHS, WARN_TOTAL=WARN_TOTAL), open(_TMP / 'loop_state.pkl', 'wb'))
# ---- 判定（原 S57 規則，分段）
J = {}
for cf in CONFIGS:
    J[cf] = {}
    cur = R[cf]['CUR']['paths']
    for c in X.FAM + X.REF:
        cp = R[cf][c]['paths']
        J[cf][c] = {sg: X.judge(cp, cur, sg) for sg in SEGJ}
        keys = list(cur)
        bd = {}
        for b in LB.BEARS:
            d = np.array([(cp[k]['bears'][b] - cur[k]['bears'][b]) * 100 for k in keys])
            bd[b] = dict(median_pp=float(np.median(d)), n_shallower=int((d > 1e-9).sum()))
        J[cf][c]['bears_paths'] = bd
        if c in X.REF:
            J[cf][c]['note'] = '參考格：數字照算，不判定、不計格數'


def verdict(j):
    tr, va = j['訓練_2008-01～2018-12'], j['驗證_2019-01～2026-10']
    if tr['clear_better'] and va['clear_better']:
        v = '長期確認：D_MA2 可升為後續候選（仍不改預設，需另立題）'
    elif va['clear_better']:
        v = '長期不確認：好處只在 2019 年後，維持『不優先』並不列後續候選'
    else:
        v = '長期不支持：撤銷候選'
    worse = [k for k in ('訓練_2008-01～2018-12', '驗證_2019-01～2026-10') if j[k]['label'] == '較差']
    return dict(verdict=v, train_label=tr['label'], train_clear=tr['clear_better'], valid_label=va['label'], valid_clear=va['clear_better'], worse_segments=worse)


main_verdict = verdict(J['v3_strict']['D_MA2'])
sens_verdict = {cf: verdict(J[cf]['D_MA2']) for cf in CONFIGS}

# ---- 20 條中位數摘要
SUM = {}
for cf in CONFIGS:
    SUM[cf] = {}
    for c in X.CELLS:
        ps = R[cf][c]['paths']; pt = R[cf][c]['path_trades']; keys = list(ps)
        med = lambda f: float(np.median([f(ps[k]) for k in keys]))
        SUM[cf][c] = dict({sg: dict(CAGR=med(lambda d: d[sg]['CAGR']), maxDD=med(lambda d: d[sg]['maxDD']), calmar=med(lambda d: d[sg]['calmar']))
                           for sg in SEGJ[:-1]},
                          calmar_origstyle=med(lambda d: d['calmar_origstyle']),
                          bears={b: med(lambda d, b=b: d['bears'][b]) for b in LB.BEARS},
                          n_mid=float(np.median([pt[k]['n_mid'] for k in keys])), avg_hold=float(np.median([pt[k]['avg_hold'] for k in keys])),
                          n_hook_warnings_sum=int(sum(pt[k]['n_hook_warnings'] for k in keys)))

# ---- 對原 S57 並列
ORIG = json.loads((AG / 's57_intramonth_exit' / 'results.json').read_text())
VER = json.loads((HERE / 'verify_orig.json').read_text())
side = {}
for c in X.CELLS:
    o = ORIG['cells'][c]
    side[c] = dict(orig_main=dict(since2019=o['main']['since2019'], maxdd_full=o['main']['maxdd_full'], calmar=o['main']['calmar'], n_mid=o['main']['n_mid'],
                                  avg_hold=o['main']['avg_hold']),
                   orig_vs_cur=o.get('vs_current') and {k: o['vs_current'][k] for k in ('calmar_median_diff', 'calmar_n_pos', 'label', 'clear_better', 'since2019_median_pp', 'maxdd_full_median_pp')},
                   restart_2015_vs_cur=VER['cells'][c].get('vs_cur_longtool'),
                   long_slice_2015_main=R['v3_strict'][c]['main']['origstyle_2015'])

nav_main = pd.DataFrame(NAV_MAIN); nav_main['e0050'] = T.bench_nav(1e6).reindex(nav_main.index)
nav_main.index.name = 'date'
nav_main.round(2).to_csv(HERE / 'nav_main.csv.gz', compression='gzip')
nav_p = pd.DataFrame(NAV_PATHS); nav_p.index.name = 'date'
nav_p.round(2).to_csv(HERE / 'nav_paths_v3.csv.gz', compression='gzip')

res = dict(id='LONG-S57', prereg_sha256=sha(HERE / 'PREREG.txt'), code_sha256={f: sha(HERE / f) for f in ('longs57lib.py', 'run_long_s57.py', 'verify_orig.py')},
           longtool_engine_sha=T.SRC_SHA, n_trials=N_TRIALS, n_trials_note='4,251（trial_ledger 最後一列）＋LONG-S23 預留 10＋LONG-S54 預留 10＋本題 5 格',
           mats=dict(week_ok=M['week_ok'], diff_MA_vs_notF_MA60=M['diff_vs_notF_MA60'], diff_MA_vs_notF_MA60_from_2008=M['diff_vs_notF_MA60_from_t0'],
                     n_week_checkdays_from_2008=int(M['WEEK'][P.t0:].sum())),
           main_verdict=main_verdict, sens_verdict=sens_verdict, judge=J, summary20=SUM, side_by_side=side,
           hook_warning_total=WARN_TOTAL, n_runs=len(CONFIGS) * len(X.CELLS) * 20,
           cells={cf: {c: dict(main=R[cf][c]['main'], paths=R[cf][c]['paths'], path_trades=R[cf][c]['path_trades']) for c in X.CELLS} for cf in CONFIGS},
           runtime_s=round(time.time() - t00, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
(HERE / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps(main_verdict, ensure_ascii=False))
print(json.dumps({cf: v['verdict'] for cf, v in sens_verdict.items()}, ensure_ascii=False))
print('warnings', WARN_TOTAL, 'done', res['runtime_s'], res['maxrss_mb'])
