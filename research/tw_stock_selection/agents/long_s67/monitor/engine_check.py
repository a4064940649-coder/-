"""MON-17 引擎檢查（只 import LONG-TOOL 引擎 longtool.py；C1／C2／C3 掛勾、少檔判定、第 0 步、警告分析全部自己寫，不 import 研究員程式）。
少檔判定：用一個「只記錄、回傳 None」的 selector 記下每個訊號列 k 的 len(default_targets)（selector 在模擬前對所有訊號列呼叫，回傳 None＝原版），
size 掛勾在執行列 t 查 k＝t−1。不用 s10lib.make_signal_s10 自己算集合（和研究員的作法不同，可順便核對等價）。
輸出 engine_check.json。python3 -I -B；同一程序只載一份面板。"""
import sys, json, gc, time
from pathlib import Path
import numpy as np, pandas as pd
MON = Path(__file__).resolve().parent; D = MON.parent; AG = D.parent; ROOT = AG.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402
t_start = time.time()
P, U = T.panel()
T0 = int(P.t0)
ODD_DAY = pd.Timestamp('2020-10-26')
NP = pd.read_csv(D / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
NM = pd.read_csv(D / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
OUT = {}


def make_cell(cell):
    """回傳 (hooks dict, rec)。rec['n'][k]＝原版名單檔數；rec 也記 C3 補進。每次 run 重建。"""
    rec = dict(n={}, add={})

    def sel_record(c):
        rec['n'][int(c.k)] = len(c.default_targets)
        return None

    if cell == 'CUR':
        return dict(selector=sel_record), rec
    if cell == 'C1':
        def size(c):
            n = rec['n'].get(int(c.t) - 1)
            if n is not None and 1 <= n <= 2:
                return min(2.0 * c.u, 0.14 * float(c.nav_hist[-1]))
            return c.u
        return dict(selector=sel_record, size=size), rec
    if cell == 'C2':
        def sel(c):
            rec['n'][int(c.k)] = len(c.default_targets)
            return [] if len(c.default_targets) <= 2 else None
        return dict(selector=sel), rec
    if cell == 'C3':
        def sel(c):
            dt = list(c.default_targets); rec['n'][int(c.k)] = len(dt)
            if len(dt) > 2:
                return None
            pool = [int(j) for j in c.ranked_ma[:10]]
            r20 = c.P.RET20[c.k]
            add = []
            for j in pool:
                if len(dt) + len(add) >= 3:
                    break
                if np.isfinite(r20[j]) and 0.05 < r20[j] <= 0.10:
                    add.append(j)
            rec['add'][int(c.k)] = add
            keep = set(dt) | set(add)
            return [j for j in pool if j in keep]
        return dict(selector=sel), rec
    raise ValueError(cell)


def run(cell, **kw):
    hk, rec = make_cell(cell)
    r = T.run(**hk, **kw)
    r.rec = rec
    return r


def nav_diff(r, col, frame):
    a = r.nav.round(2); b = frame[col]
    return int((a.to_numpy() != b.to_numpy()).sum()), float(np.abs(a.to_numpy() - b.to_numpy()).max())


# ---------------- 1. 重跑對 nav 檔
CMAP = {'CUR': 'CUR', 'C1': 'C1_double', 'C2': 'C2_skip', 'C3': 'C3_fill3'}
rerun = {}
MAIN = {}
for cell in ('CUR', 'C1', 'C2', 'C3'):
    r = run(cell)
    rerun[f'{cell}|main_v3_strict'] = nav_diff(r, f'{CMAP[cell]}|v3_strict', NM)
    MAIN[cell] = r
for cell, kw, col in (('C1', dict(cost='x2'), 'C1_double|v3_x2'), ('C1', dict(version='v2'), 'C1_double|v2_strict')):
    r = run(cell, **kw); rerun[col] = nav_diff(r, col, NM); del r
T.COSTS['mon_x125'] = dict(cmult=1.25, xslip=0.003, oddx=0.0); T.COST_KEYS['mon_x125'] = 'mon_x125'
for cell in ('CUR', 'C1'):
    r = run(cell, cost='mon_x125'); rerun[f'{CMAP[cell]}|v3_x125'] = nav_diff(r, f'{CMAP[cell]}|v3_x125', NM); del r
PATHS_CHK = [('C1', 6e5, 3, 'C1_double|60萬|+3'), ('C1', 2e6, 1, 'C1_double|200萬|+1'), ('C1', 1.5e6, 2, 'C1_double|150萬|+2'), ('C3', 8e5, 2, 'C3_fill3|80萬|+2')]
for cell, cap, s, col in PATHS_CHK:
    r = run(cell, capital=cap, shift=s); rerun[col] = nav_diff(r, col, NP); del r
gc.collect()
OUT['rerun_days_diff_maxabs'] = rerun
print('rerun', rerun, f'{time.time()-t_start:.0f}s', flush=True)

# ---------------- 2. C1 加倍買進抽查
r1 = MAIN['C1']; rc = MAIN['CUR']
few12 = {k for k, n in r1.rec['n'].items() if 1 <= n <= 2}
few02 = {k for k, n in r1.rec['n'].items() if n <= 2}
OUT['few_months'] = dict(n_sig=len(r1.rec['n']), le2=len(few02), one_two=len(few12),
                         train_le2=sum(1 for k in few02 if P.IDX[k] < pd.Timestamp('2019-01-01')),
                         train_months=sum(1 for k in r1.rec['n'] if P.IDX[k] < pd.Timestamp('2019-01-01')))
lg = r1.trades_j.copy()
navv = r1.nav.to_numpy()
lg['nav_prev'] = navv[lg['ent_t'].to_numpy() - 1 - T0]
lg['few'] = lg['sig_t'].isin(few12)
lg['ent_date'] = pd.to_datetime(lg['ent_date'])
lg['open'] = [float(P.O[t, j]) for t, j in zip(lg['ent_t'], lg['j'])]
lg['val_over_nav'] = lg['shares'] * lg['open'] / lg['nav_prev']
lg['cost_over_nav'] = lg['cost'] / lg['nav_prev']
fl = lg[lg['few']].sort_values('ent_t').reset_index(drop=True)
OUT['c1_main_buys'] = dict(n_all=int(len(lg)), n_few=int(len(fl)), max_cost_over_nav_few=float(fl['cost_over_nav'].max()), max_val_over_nav_few=float(fl['val_over_nav'].max()),
                           median_cost_over_nav_few=float(fl['cost_over_nav'].median()),
                           max_cost_over_nav_other=float(lg.loc[~lg['few'], 'cost_over_nav'].max()), median_cost_over_nav_other=float(lg.loc[~lg['few'], 'cost_over_nav'].median()),
                           n_over_014_cost=int((lg['cost_over_nav'] > 0.14 + 1e-9).sum()),
                           pre_odd_buys=int((lg['ent_date'] < ODD_DAY).sum()), pre_odd_not_lot=int(((lg['ent_date'] < ODD_DAY) & (lg['shares'] % 1000 != 0)).sum()),
                           post_odd_buys=int((lg['ent_date'] >= ODD_DAY).sum()), post_odd_oddlot=int(((lg['ent_date'] >= ODD_DAY) & (lg['shares'] % 1000 != 0)).sum()))
# 全 20 條 C1 的整張檢查放在第 6 節
idx = np.unique(np.linspace(0, len(fl) - 1, 10).round().astype(int))
asoul = None; samp = []
for i in idx:
    y = fl.iloc[i]; d = str(y['ent_date'].date()); code = str(y['code'])
    if y['ent_date'] < pd.Timestamp('2015-07-01'):
        if asoul is None:
            asoul = pd.read_csv(ROOT / 'raw' / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'open'], dtype={'code': str})
            asoul['date'] = asoul['date'].astype(str)
        m = asoul[(asoul['date'] == d) & (asoul['code'] == code)]
        raw = float(m['open'].iloc[0]) if len(m) else None; src = 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz'
    else:
        fp = ROOT / 'raw' / 'tsd_extra' / 'daily' / d[:4] / f'{d[:7]}.parquet'
        q = pd.read_parquet(fp, columns=['date', 'code', 'open'])
        m = q[(q['date'].astype(str).str[:10] == d) & (q['code'].astype(str) == code)]
        raw = float(m['open'].iloc[0]) if len(m) else None; src = f'raw/tsd_extra/daily/{d[:4]}/{fp.name}'
    samp.append(dict(date=d, code=code, shares=int(y['shares']), panel_open=float(y['open']), raw_open=raw, src=src, cost=float(y['cost']), nav_prev=float(y['nav_prev']),
                     cost_over_navprev=float(y['cost_over_nav']), val_over_navprev=float(y['val_over_nav']), lot_ok=bool(y['ent_date'] >= ODD_DAY or y['shares'] % 1000 == 0),
                     open_ok=bool(raw is not None and abs(raw - float(y['open'])) < 1e-6), cost_over_sh_open=float(y['cost'] / (y['shares'] * y['open']))))
del asoul; gc.collect()
OUT['c1_sample'] = samp
print('sample', json.dumps(samp, ensure_ascii=False)[:1500], flush=True)

# ---------------- 3. 第 0 步（現行主跑）
E50O = rc.daily['e50O']; E50C = rc.daily['e50C']
ct = rc.trades_j.copy()
ct = ct[ct['why'] != 'open_end'].copy()
ct['n'] = ct['sig_t'].map(rc.rec['n'])
ct['ent_date'] = pd.to_datetime(ct['ent_date']); ct['exit_date'] = pd.to_datetime(ct['exit_date']); ct['sig_date'] = pd.to_datetime(ct['sig_date'])
ct['r50'] = E50O.reindex(ct['exit_date']).to_numpy() / E50O.reindex(ct['ent_date']).to_numpy() - 1
ct['ex'] = ct['ret'] - ct['r50']
ct['grp'] = np.where(ct['n'] <= 2, '≤2', np.where(ct['n'] <= 4, '3～4', '≥5'))
PER = {'p1': ('2008-01-01', '2015-06-30'), 'p2': ('2015-07-01', '2018-12-31'), 'valid': ('2019-01-01', '2026-12-31'), 'full': ('2008-01-01', '2026-12-31')}


def step0(df, by):
    o = {}
    for pn, (a, b) in PER.items():
        z = df[(df[by] >= a) & (df[by] <= b)]
        tot = z['pnl'].sum(); o[pn] = {}
        for g, w in z.groupby('grp'):
            mm = w.groupby(w['sig_t'])['ex'].mean()
            tt = float(mm.mean() / mm.std(ddof=1) * np.sqrt(len(mm))) if len(mm) > 1 else float('nan')
            o[pn][g] = dict(n=int(len(w)), mean_ret=float(w['ret'].mean()), mean_r50=float(w['r50'].mean()), mean_ex=float(w['ex'].mean()),
                            pnl_share=float(w['pnl'].sum() / tot), pnl=float(w['pnl'].sum()), month_t=tt, n_months=int(len(mm)))
        o[pn]['_total_pnl'] = float(tot)
    return o


OUT['step0_by_ent_date'] = step0(ct, 'ent_date')
OUT['step0_by_sig_date'] = step0(ct, 'sig_date')
# C1 主跑實際加倍的交易（少檔 1～2 檔月份的買進，已平倉）
c1t = r1.trades_j.copy(); c1t = c1t[(c1t['why'] != 'open_end') & c1t['sig_t'].isin(few12)].copy()
c1t['ent_date'] = pd.to_datetime(c1t['ent_date']); c1t['exit_date'] = pd.to_datetime(c1t['exit_date'])
c1t['r50'] = E50O.reindex(c1t['exit_date']).to_numpy() / E50O.reindex(c1t['ent_date']).to_numpy() - 1
c1t['ex'] = c1t['ret'] - c1t['r50']; c1t['grp'] = '≤2'
OUT['step0_c1_doubled'] = step0(c1t, 'ent_date')
# C1 對現行的 p1 損益差（主跑；描述）
print('step0', json.dumps({k: v for k, v in OUT['step0_by_ent_date'].items()}, ensure_ascii=False)[:2500], flush=True)

# ---------------- 4. hook 警告分析（C1 主跑＋20 條）
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
warn = dict(total=0, by_kind={}, few=0, other=0, few_cur_bought=0, few_cur_also_skip_or_absent=0, few_blk_min_equal=True, details_main=[], few_ratio=[])
c1_lot_viol = 0; c1_buys_pre = 0; few_buys_total = 0
for s in range(4):
    for cap in CAPS:
        a = run('C1', capital=cap, shift=s) if not (s == 0 and cap == 1e6) else r1
        b = run('CUR', capital=cap, shift=s) if not (s == 0 and cap == 1e6) else rc
        f12 = {k for k, n in a.rec['n'].items() if 1 <= n <= 2}
        warn['total'] += len(a.hook_warnings)
        if len(a.hook_warnings) != a.stats['blk_min']:
            warn['few_blk_min_equal'] = False
        cb = b.trades_j
        bought = set(zip(cb['ent_t'].astype(int), cb['j'].astype(int)))
        for w in a.hook_warnings:
            warn['by_kind'][w['kind']] = warn['by_kind'].get(w['kind'], 0) + 1
            if (w['t'] - 1) in f12:
                warn['few'] += 1
                j = int(P.ci[w['code']])
                warn['few_ratio'].append(w.get('bought_value', np.nan) / w['target'])
                if (w['t'], j) in bought:
                    warn['few_cur_bought'] += 1
                else:
                    warn['few_cur_also_skip_or_absent'] += 1
                if s == 0 and cap == 1e6:
                    warn['details_main'].append(dict(w, cur_bought=bool((w['t'], j) in bought)))
            else:
                warn['other'] += 1
        al = a.trades_j
        dts = P.IDX[al['ent_t'].to_numpy()]
        pre = dts < ODD_DAY
        c1_buys_pre += int(pre.sum()); c1_lot_viol += int(((al['shares'].to_numpy() % 1000) != 0)[pre].sum())
        few_buys_total += int(al['sig_t'].isin(f12).sum())
        if not (s == 0 and cap == 1e6):
            del a, b
        gc.collect()
warn['few_ratio'] = dict(n=len(warn['few_ratio']), min=float(np.nanmin(warn['few_ratio'])) if warn['few_ratio'] else None,
                         max=float(np.nanmax(warn['few_ratio'])) if warn['few_ratio'] else None)
warn['c1_20paths_buys_pre_20201026'] = c1_buys_pre; warn['c1_20paths_not_whole_lot_pre'] = c1_lot_viol
warn['c1_20paths_few_month_buys_executed'] = few_buys_total
OUT['hook_warnings_c1_20paths'] = warn
print('warn', json.dumps(warn, ensure_ascii=False, default=str)[:2500], f'{time.time()-t_start:.0f}s', flush=True)
json.dump(OUT, open(MON / 'engine_check.json', 'w'), ensure_ascii=False, indent=1, default=str)
print('done', f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB')
