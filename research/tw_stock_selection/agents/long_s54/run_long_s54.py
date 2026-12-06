#!/usr/bin/env python3
"""LONG-S54：S54 大盤濾網家族（0050 轉弱暫停新買；主要判定格 MA120_CASH）規則不改，2008-01～2026-10 長期帳戶重跑。
用法：python3 -I -B run_long_s54.py   （只跑一次：results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
規格與判定見 PREREG.txt。用 agents/long_tool/longtool.py（不改工具、不改任何既有檔）。掛勾程式碼全部在本檔。"""
import sys, json, time, hashlib, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert not (HERE / 'results.json').exists(), 'results.json 已存在：本題 run 只跑一次'
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與登記的 sha256 不符'
_code = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().splitlines() if l.strip())
assert _code.get('run_long_s54.py') == sha(Path(__file__)), '程式與 CODE.sha256 不符'

sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                           # noqa: E402
LB = T.LB
t_start = time.time()

N_LEDGER, N_S23, N_CELLS = 4251, 10, 7
N_TRIALS = N_LEDGER + N_S23 + N_CELLS                          # 4,268（PREREG 第五節）
_last = (AG / 'data_monitor' / 'trial_ledger.csv').read_text().strip().splitlines()[-1].split(',')
assert int(_last[2]) == N_LEDGER, f'trial_ledger 最後一列不是 {N_LEDGER}：{_last}'

P, U = T.panel()
E = np.asarray(P.E50, float)
assert P.t0 == 247 and str(P.IDX[0].date()) == '2007-01-02' and np.isfinite(E[:P.t0]).all()

RUN = [('MA60', 'E50'), ('MA120', 'E50'), ('R60', 'E50'), ('MA60', 'CASH'), ('MA120', 'CASH'), ('MA200', 'CASH'), ('R60', 'CASH')]
CELLS = [f'{i}_{a}' for i, a in RUN]
CUR = 'NONE'
CFGS = [CUR] + CELLS
MAIN = 'MA120_CASH'
SHORT = {'NONE': 0}                                            # 暖機不足（視為不弱）的訊號列計數


def weak(ind, k):
    """原 S54 run.py weak() 逐字搬來：只用 ≤ k 的 0050 含息還原收盤。True＝弱（暫停新買）。"""
    if ind == 'R60':
        if k - 60 < 0 or not (np.isfinite(E[k]) and np.isfinite(E[k - 60])):
            SHORT[ind] = SHORT.get(ind, 0) + 1
            return False
        return bool(E[k] / E[k - 60] - 1 <= 0)
    n = int(ind[2:])
    w = E[max(0, k - n + 1):k + 1]
    if len(w) < n or np.isfinite(w).sum() < n:
        SHORT[ind] = SHORT.get(ind, 0) + 1
        return False
    return bool(not (E[k] > w.mean()))


def make_hooks(ind, act, never=False):
    """工廠函式：每次 run 重建（README 規則 5）。selector 只用 ≤ k；account 只用 state（由 ≤ t−1 決定），不讀 cash／v50／B／navO_today。"""
    state = dict(exec={}, trig=[])

    def sel(c):
        w = False if never else weak(ind, c.k)
        state['exec'][c.t_exec] = w
        state['trig'].append((int(c.k), bool(w)))
        return [] if w else None

    def acc(c):
        if c.t in state['exec']:
            return {'idle': 'cash' if state['exec'][c.t] else 'e50'}
        return None
    return dict(selector=sel, account=(acc if act == 'CASH' else None)), state


def hooks_for(cfg):
    if cfg == CUR:
        return {}, None
    ind, act = cfg.split('_')
    return make_hooks(ind, act)


# ------------------------------------------------------------------ 驗收（只比逐位，不印報酬）
acc = {}
base_main = T.run()
acc['K3_base_final_nav'] = round(float(base_main.nav.iloc[-1]), 2)
acc['K3_ok'] = acc['K3_base_final_nav'] == 52939143.42
assert acc['K3_ok'], '驗收 K3 失敗'
hk, _ = make_hooks('MA120', 'CASH', never=True)
r = T.run(**hk)
acc['K2_never_weak_bitwise'] = bool(np.array_equal(r.nav.to_numpy(), base_main.nav.to_numpy()) and len(r.trades) == len(base_main.trades))
assert acc['K2_never_weak_bitwise'], '驗收 K2 失敗'
del r

# K1：原 S54 寫法（simulate_s10 原始碼做原 S54 的 3 處替換＝cashmode；sig／rank 直接改）在同一長期面板上重做
import inspect                                                  # noqa: E402
s10lib = T.s10lib
_S0 = inspect.getsource(s10lib.simulate_s10)
_R54 = [
    ("def simulate_s10(", "def simulate_s54("),
    ("exec_mode='open', trail=None, trail_daily=True, requal=None):",
     "exec_mode='open', trail=None, trail_daily=True, requal=None, cashmode=None):"),
    ("""        elif cash >= sweep_min:
            f = max(minfee, cash * fee)""",
     """        elif cashmode is not None and cashmode[t]:
            gap = B - v50
            if gap >= sweep_min and cash >= sweep_min:
                x = min(cash, gap)
                f = max(minfee, x * fee); val = (x - f) / (1 + sl50)
                st['e50_cost'] += x - val; st['e50_orders'] += 1
                v50 += val; cash -= x
            elif -gap >= sweep_min:
                y = -gap
                g = y * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm
                v50 -= y; cash += net; st['e50_cost'] += y - net; st['e50_orders'] += 1
        elif cash >= sweep_min:
            f = max(minfee, cash * fee)"""),
]
_S = _S0
for a, b in _R54:
    assert _S.count(a) == 1
    _S = _S.replace(a, b)
_G = dict(s10lib.__dict__)
exec(compile(_S, '<long_s54 simulate_s54>', 'exec'), _G)
simulate_s54 = _G['simulate_s54']
T._set_version('v3')
S2b, _, _sg = T._signal(P, U, T.surge_rt('B2'), 0, None)
ks = [int(x['k']) for x in S2b['info']]
kw0 = dict(cost=T.COSTS['strict'], capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10)
for cfg in ('MA120_CASH', 'MA120_E50'):
    ind, act = cfg.split('_')
    wk = [weak(ind, k) for k in ks]
    sig = S2b['sig'].copy(); rank = S2b['rank'].copy()
    for w, k in zip(wk, ks):
        if w:
            sig[k, :] = False; rank[k, :] = np.nan
    S2 = dict(S2b); S2['sig'] = sig; S2['rank'] = rank
    if act == 'CASH':
        cm = np.zeros(P.T, bool)
        for i, (w, k) in enumerate(zip(wk, ks)):
            a = k + 1; b = (ks[i + 1] + 1) if i + 1 < len(ks) else P.T
            if w:
                cm[a:b] = True
        nav0, lg0, _ = simulate_s54(P, S2, U, cashmode=cm, **kw0)
    else:
        nav0, lg0, _ = s10lib.simulate_s10(P, S2, U, **kw0)
    hk, _ = make_hooks(ind, act)
    r = T.run(**hk)
    acc[f'K1_{cfg}_bitwise'] = bool(np.array_equal(r.nav.to_numpy(), nav0.to_numpy()) and len(r.trades) == len(lg0))
    assert acc[f'K1_{cfg}_bitwise'], f'驗收 K1 {cfg} 失敗'
    del r, nav0, lg0, S2, sig, rank
del S2b, _sg; gc.collect()
SHORT.clear(); SHORT['NONE'] = 0
acc['ok'] = True
acc['src_sha'] = dict(simulate_s10=hashlib.sha256(_S0.encode()).hexdigest(), simulate_s54_copy=hashlib.sha256(_S.encode()).hexdigest(),
                      longtool_engine=T.SRC_SHA['simulate_lt'])
print('驗收通過', json.dumps(acc, ensure_ascii=False), f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)

# ------------------------------------------------------------------ 主口徑 20 條路徑（v3、嚴成本、B2）
TV = dict(train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), p1=('2008-01', '2015-06'), p2=('2015-07', '2018-12'), full=('2008-01', '2026-10'))
REP_BEAR = dict(train='2008', valid='2024-07～2025-04', p1='2008')


def path_metrics(nav):
    o = {}
    for k, (a, b) in TV.items():
        w = LB.window(nav, a, b)
        o[k] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], calmar=w['calmar'], sharpe=w['sharpe'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    w19 = LB.window(nav, '2019-01', '2026-10'); w157 = LB.window(nav, '2015-07', '2026-10')
    o['orig_def'] = dict(since2019=w19['CAGR'], maxdd_2015_07=w157['maxDD'], calmar=w19['CAGR'] / abs(w157['maxDD']))
    return o


PATHS = {}
NAVP = {}
TRIG = {}
MAINRES = {}
for cfg in CFGS:
    PATHS[cfg] = {}
    for s in (0, 1, 2, 3):
        for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
            hk, stt = hooks_for(cfg)
            r = T.run(shift=s, capital=cap, **hk)
            key = f'{int(cap / 1e4)}萬|+{s}'
            m = path_metrics(r.nav)
            m.update(n_trades=int(len(r.trades)), n_account_actions=int(len(r.account_log)), hook_warning_counts=dict(r.hook_warning_counts),
                     final_nav=float(r.nav.iloc[-1]))
            PATHS[cfg][key] = m
            NAVP[f'{cfg}|{key}'] = r.nav.round(2)
            if s == 0 and cap == 1e6:
                MAINRES[cfg] = r
                if stt is not None:
                    TRIG[cfg] = stt['trig']
            else:
                del r
            gc.collect()
    print('路徑', cfg, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
KEYS = list(PATHS[CUR])


def judge(cfg, seg):
    g = lambda c, f: np.array([PATHS[c][p][seg][f] for p in KEYS])
    dC = g(cfg, 'calmar') - g(CUR, 'calmar')
    dR = (g(cfg, 'CAGR') - g(CUR, 'CAGR')) * 100
    dD = (g(cfg, 'maxDD') - g(CUR, 'maxDD')) * 100
    bk = REP_BEAR.get(seg)
    nC, mC = int((dC > 1e-12).sum()), float(np.median(dC))
    lab = '較好' if (mC >= 0.10 and nC >= 15) else ('較差' if (mC <= -0.10 and nC <= 5) else '差不多')
    o = dict(calmar_median=float(np.median(g(cfg, 'calmar'))), calmar_cur_median=float(np.median(g(CUR, 'calmar'))),
             cagr_median=float(np.median(g(cfg, 'CAGR'))), cagr_cur_median=float(np.median(g(CUR, 'CAGR'))),
             maxdd_median=float(np.median(g(cfg, 'maxDD'))), maxdd_cur_median=float(np.median(g(CUR, 'maxDD'))),
             dC_median=mC, dC_n_pos=nC, cagr_diff_median_pp=float(np.median(dR)), cagr_n_pos=int((dR > 1e-9).sum()),
             maxdd_diff_median_pp=float(np.median(dD)), maxdd_n_shallower=int((dD > 1e-9).sum()), label=lab)
    if bk is not None:
        dB = np.array([(PATHS[cfg][p]['bears'][bk] - PATHS[CUR][p]['bears'][bk]) * 100 for p in KEYS])
        o.update(rep_bear=bk, rep_bear_diff_median_pp=float(np.median(dB)), rep_bear_n_shallower=int((dB > 1e-9).sum()))
        o['clear_better'] = bool(lab == '較好' and o['cagr_diff_median_pp'] >= -3 and o['rep_bear_n_shallower'] >= 15)
    return o


def judge_orig(cfg):
    g = lambda c, f: np.array([PATHS[c][p]['orig_def'][f] for p in KEYS])
    dC = g(cfg, 'calmar') - g(CUR, 'calmar'); dR = (g(cfg, 'since2019') - g(CUR, 'since2019')) * 100
    dB = np.array([(PATHS[cfg][p]['bears']['2024-07～2025-04'] - PATHS[CUR][p]['bears']['2024-07～2025-04']) * 100 for p in KEYS])
    nC, mC = int((dC > 1e-12).sum()), float(np.median(dC))
    lab = '較好' if (mC >= 0.10 and nC >= 15) else ('較差' if (mC <= -0.10 and nC <= 5) else '差不多')
    return dict(calmar_median=float(np.median(g(cfg, 'calmar'))), since2019_median=float(np.median(g(cfg, 'since2019'))),
                maxdd_2015_07_median=float(np.median(g(cfg, 'maxdd_2015_07'))), dC_median=mC, dC_n_pos=nC,
                since2019_diff_median_pp=float(np.median(dR)), b24_n_shallower=int((dB > 1e-9).sum()), label=lab,
                clear_better=bool(lab == '較好' and float(np.median(dR)) >= -3 and int((dB > 1e-9).sum()) >= 15))


JUDGE = {c: {seg: judge(c, seg) for seg in ('train', 'valid', 'p1', 'p2', 'full')} for c in CELLS}
ORIGDEF = {c: judge_orig(c) for c in CELLS}
ORIGDEF[CUR] = dict(calmar_median=float(np.median([PATHS[CUR][p]['orig_def']['calmar'] for p in KEYS])),
                    since2019_median=float(np.median([PATHS[CUR][p]['orig_def']['since2019'] for p in KEYS])),
                    maxdd_2015_07_median=float(np.median([PATHS[CUR][p]['orig_def']['maxdd_2015_07'] for p in KEYS])))
PATHMED = {c: {seg: dict(CAGR=float(np.median([PATHS[c][p][seg]['CAGR'] for p in KEYS])),
                         maxDD=float(np.median([PATHS[c][p][seg]['maxDD'] for p in KEYS])),
                         calmar=float(np.median([PATHS[c][p][seg]['calmar'] for p in KEYS])),
                         CAGR_min=float(min(PATHS[c][p][seg]['CAGR'] for p in KEYS)), CAGR_max=float(max(PATHS[c][p][seg]['CAGR'] for p in KEYS)))
               for seg in TV} for c in CFGS}
for c in CFGS:
    PATHMED[c]['bears_median'] = {b: float(np.median([PATHS[c][p]['bears'][b] for p in KEYS])) for b in LB.BEARS}

mj = JUDGE[MAIN]
PRIMARY = dict(cell=MAIN, train=mj['train']['label'], train_clear=mj['train']['clear_better'], valid=mj['valid']['label'], valid_clear=mj['valid']['clear_better'],
               both_better=bool(mj['train']['label'] == '較好' and mj['valid']['label'] == '較好'))
PRIMARY['verdict'] = ('長期改變原結論：MA120_CASH 列為後續候選（仍不改預設）' if (PRIMARY['train_clear'] and PRIMARY['valid_clear'])
                      else '長期維持原結論：不列候選、不改預設')

# S17 報酬口徑（描述）
S17 = {}
for seg in ('train', 'valid', 'p1'):
    meds = {c: PATHMED[c][seg]['CAGR'] for c in CFGS}
    fm = float(np.median(list(meds.values()))); p3 = (meds[CUR] - fm) * 100
    lab = {}
    for c in CELLS:
        jj = JUDGE[c][seg]
        lab[c] = '比現行好' if (jj['cagr_n_pos'] >= 15 and jj['cagr_diff_median_pp'] >= 2) else ('比現行差' if (jj['cagr_n_pos'] <= 5 and jj['cagr_diff_median_pp'] <= -2) else '差不多')
    S17[seg] = dict(family_median=fm, current_median=meds[CUR], P3_pp=p3, verdict='現行偏樂觀（被挑過）' if p3 >= 3 else '沒被挑過', cell_labels=lab)
# CASH − E50
ACT = {}
for ind in ('MA60', 'MA120', 'R60'):
    ACT[ind] = {seg: dict(calmar=float(np.median([PATHS[f'{ind}_CASH'][p][seg]['calmar'] - PATHS[f'{ind}_E50'][p][seg]['calmar'] for p in KEYS])),
                          cagr_pp=float(np.median([(PATHS[f'{ind}_CASH'][p][seg]['CAGR'] - PATHS[f'{ind}_E50'][p][seg]['CAGR']) * 100 for p in KEYS])),
                          maxdd_pp=float(np.median([(PATHS[f'{ind}_CASH'][p][seg]['maxDD'] - PATHS[f'{ind}_E50'][p][seg]['maxDD']) * 100 for p in KEYS])))
                for seg in ('train', 'valid', 'p1')}
print('判定', json.dumps(PRIMARY, ensure_ascii=False), f'{time.time()-t_start:.0f}s', flush=True)

# ------------------------------------------------------------------ 主跑 report＋敏感度
REPORTS = {}; NAVM = {}; MAINSTATS = {}
VARIANTS = [('v3_strict_B2', dict()), ('v3_x2_B2', dict(cost='x2')), ('v2_strict_B2', dict(version='v2')), ('v3_strict_MASK', dict(rule='MASK'))]
for vname, vkw in VARIANTS:
    for cfg in CFGS:
        if vname == 'v3_strict_B2':
            r = MAINRES[cfg]
        else:
            hk, _ = hooks_for(cfg)
            r = T.run(**vkw, **hk)
        rep = T.report(r, N_TRIALS, bench='base')
        REPORTS[f'{cfg}|{vname}'] = rep
        NAVM[f'{cfg}|{vname}'] = r.nav.round(2)
        MAINSTATS[f'{cfg}|{vname}'] = dict(n_trades=int(len(r.trades)), n_account_actions=int(len(r.account_log)),
                                           hook_warning_counts=dict(r.hook_warning_counts), stats={k: r.stats[k] for k in ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'shrunk', 'e50_orders') if k in r.stats},
                                           final_nav=float(r.nav.iloc[-1]), meta={k: v for k, v in r.meta.items() if k not in ('runtime_s', 'maxrss_mb')})
        if vname != 'v3_strict_B2':
            del r
        gc.collect()
    print('敏感度', vname, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
REP0050 = T.report(T.bench_nav(), N_TRIALS, bench=None)
HOOKW_TOTAL = {}
for d in list(MAINSTATS.values()) + [m for c in PATHS.values() for m in c.values()]:
    for k, v in d['hook_warning_counts'].items():
        HOOKW_TOTAL[k] = HOOKW_TOTAL.get(k, 0) + int(v)

# ------------------------------------------------------------------ 觸發（位移 0）＋與原 S54 對帳
orig = json.loads((AG / 's54_market_filter_family' / 'results.json').read_text())
TRIGOUT = {}
for c, tr in TRIG.items():
    d = [(str(P.IDX[k].date()), w) for k, w in tr]
    wd = [x for x, w in d if w]
    per = lambda a, b: int(sum(1 for x, w in d if w and a <= x <= b))
    rows = lambda a, b: int(sum(1 for x, w in d if a <= x <= b))
    o = dict(n_rows=len(d), n_weak=len(wd), weak_2008_2015H1=per('2008-01-01', '2015-06-30'), rows_2008_2015H1=rows('2008-01-01', '2015-06-30'),
             weak_2015H2_2018=per('2015-07-01', '2018-12-31'), rows_2015H2_2018=rows('2015-07-01', '2018-12-31'),
             weak_2019_on=per('2019-01-01', '2026-12-31'), rows_2019_on=rows('2019-01-01', '2026-12-31'), weak_dates=wd)
    om = set(orig['cells'][c]['trigger_shift0']['months'])
    lm = {x: w for x, w in d}
    common = [x for x in lm if x >= '2015-07-01' and (x in om or True)]
    o_rows_after = [x for x in lm if x >= '2015-07-01']
    o['vs_orig'] = dict(orig_n_weak=len(om), orig_weak_dates_in_long_signal_dates=int(sum(1 for x in om if x in lm)),
                        orig_weak_dates_also_weak_long=int(sum(1 for x in om if lm.get(x) is True)),
                        long_weak_since_2015H2=int(sum(1 for x in o_rows_after if lm[x])),
                        long_weak_since_2015H2_also_orig=int(sum(1 for x in o_rows_after if lm[x] and x in om)))
    TRIGOUT[c] = o
ORIGS54 = {c: dict(path=orig['cells'][c]['path'], vs_current=orig['cells'][c].get('vs_current')) for c in ['NONE'] + CELLS}

# ------------------------------------------------------------------ 對照：S139 A（v3）、LONG-S119
s119 = json.loads((AG / 'long_s119' / 'results.json').read_text())['bears_table']['v3']
tobp = lambda v: {k: (x['mdd'] * 100 if isinstance(x, dict) else float(x)) for k, x in v.items()}
COMP = {k: tobp(s119[k]) for k in ('SURGE原版', 'S139_A(費半年線放空TX)', 'S119_close', 'S119_open_chart', 'SURGE50＋S119_close50', 'SURGE50＋S119_open_chart50', '0050')}
s139 = json.loads((AG / 'long_base_v3' / 's139_on_v3.json').read_text())
COMP_SRC = dict(file_s119='agents/long_s119/results.json bears_table.v3', file_s139='同上（S139_A 欄＝long_base_v3/s139_on_v3.json 的 v3|strict|A）')

# ------------------------------------------------------------------ 輸出
pd.DataFrame(NAVM).to_csv(HERE / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(NAVP).to_csv(HERE / 'nav_paths_v3.csv.gz', index_label='date')
res = dict(id='LONG-S54', prereg_sha256=sha(HERE / 'PREREG.txt'), code_sha256=sha(Path(__file__)), n_trials=N_TRIALS,
           n_trials_note=f'{N_LEDGER}（trial_ledger 最後一列）＋LONG-S23 預留 {N_S23}＋本題 {N_CELLS} 格；總監依實際更正',
           acceptance=acc, warmup_short_rows=dict(SHORT), primary=PRIMARY, judge=JUDGE, judge_orig_definition=ORIGDEF, path_medians=PATHMED,
           s17_return_rule=S17, cash_minus_e50=ACT, reports=REPORTS, report_0050=REP0050, main_stats=MAINSTATS, hook_warning_total=HOOKW_TOTAL,
           paths=PATHS, path_keys=KEYS, triggers_shift0=TRIGOUT, original_s54=ORIGS54, comparison_bears_pct=COMP, comparison_src=COMP_SRC,
           runtime_s=round(time.time() - t_start, 1), maxrss_mb=T.rss_mb())
(HERE / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
print('done', res['runtime_s'], 's', res['maxrss_mb'], 'MB')
