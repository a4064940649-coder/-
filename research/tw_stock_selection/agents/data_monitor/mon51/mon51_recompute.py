#!/usr/bin/env python3
"""MON-51 重算：MIX-05（月底判環境 × MIX-02 凍結選股）歷史診斷的獨立重算與無前視檢查。
python3 -I -B -W ignore mon51_recompute.py > recompute_stdout.txt
不 import agents/mix05、agents/mix04 任何程式；引擎＝mon51_lib.mix04（監控員自寫，複製自 mon48_lib），判斷日（月底／前後移／月中）、落後、遲滯、
切換與成本拆分、D8 都依 MIX-05 PREREG 文字在本檔自寫。只讀 agents/mix05 的結果檔做比對；只寫 mon51/ 下的 .csv。"""
import sys, json, math, time, pickle, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon51_lib as M  # noqa: E402

MIX5 = M.AG / 'mix05'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon51'); SCR.mkdir(parents=True, exist_ok=True)
T_ = time.time()
D = M.load(); F = M.frozen_scores(D); EO = M.e50_open(D)
IDX = D['IDX']; E = D['E50']; Tn = len(IDX)
t0 = int(np.where(IDX == M.T0)[0][0])
g = M.regime(E)
print(f'載入 {time.time()-T_:.1f} 秒；IDX {IDX[0].date()}～{IDX[-1].date()}（{Tn} 日）；t0 {IDX[t0].date()}；環境＝frozen_scores reg_daily {bool(np.array_equal(g, F["reg_daily"]))}')

# ======================================================== 判斷日（自寫，依 PREREG 三-2、五 D3／D4）
per = IDX.to_period('M')
pos = pd.Series(np.arange(Tn), index=IDX)
me_all = pos.groupby(per).max().to_numpy()
last_p = per[-1]
ME = np.array([t for t in me_all if per[t] < last_p], int)          # 完整月的最後交易日（排除資料最後一個未完月）
def shifted(k):
    x = ME + k
    return np.unique(x[(x >= 0) & (x < Tn)])
MID = pos[IDX.day <= 15].groupby(per[IDX.day <= 15]).max().to_numpy()
DEC = {'me': ME, **{f'sh{k:+d}': shifted(k) for k in (-3, -2, -1, 1, 2, 3)}, 'mid': MID}


def held(dec):
    h = np.full(Tn, 1, int); cur = 1; s = set(int(x) for x in dec)
    for t in range(Tn):
        if t in s:
            cur = int(g[t])
        h[t] = cur
    return h


H = {k: held(v) for k, v in DEC.items()}
h = H['me']
print(f'月底判斷日 {len(ME)}（≥t0：{int((ME >= t0).sum())}）；h 改變次數（t0 後）{int((np.diff(h[t0:]) != 0).sum())}；日判 g 改變（t0 後）{int((np.diff(g[t0:]) != 0).sum())}')

nh = pd.read_csv(MIX5 / 'nav_hist.csv.gz', parse_dates=['date']).set_index('date')
R = json.load(open(MIX5 / 'results_hist.json'))
print(f"  h 與 nav_hist.regime_monthend_held 逐日相同 {bool((nh['regime_monthend_held'].to_numpy() == h[t0:]).all())}；g 與 regime_daily_close 相同 {bool((nh['regime_daily_close'].to_numpy() == g[t0:]).all())}")

CELL = {'M3': M.CELLS['B3'], 'M4': M.CELLS['B4'], 'C_SEL': M.CELLS['C_SEL']}
spec = [('M3', 'M3', 'me', 1.0), ('M4', 'M4', 'me', 1.0), ('C_SEL', 'C_SEL', 'me', 1.0), ('B3_daily', 'M3', None, 1.0), ('B4_daily', 'M4', None, 1.0),
        ('M3__x2', 'M3', 'me', 2.0), ('M4__x2', 'M4', 'me', 2.0), ('C_SEL__x2', 'C_SEL', 'me', 2.0)]
for c in ('M3', 'M4'):
    for k in ('sh-3', 'sh-2', 'sh-1', 'sh+1', 'sh+2', 'sh+3', 'mid'):
        spec.append((f'{c}__{k}', c, k, 1.0))
res = {}
for nm, c, dk, ck in spec:
    res[nm] = M.mix04(D, F, CELL[c], g, EO, ck=ck, decide=None if dk is None else set(int(x) for x in DEC[dk]))
pickle.dump(res, open(SCR / 'runs.pkl', 'wb'))
e50 = pd.Series(E, IDX).iloc[t0:]; e50 = e50 / e50.iloc[0] * M.CAP0
navs = {n: r['nav'] for n, r in res.items()}; navs['E50'] = e50
print(f'模擬 {len(spec)} 條完成 {time.time()-T_:.1f} 秒')

# ======================================================== 1 逐日淨值比對（nav_hist 有的欄）
print('== 1 逐日淨值（我的引擎 vs agents/mix05/nav_hist.csv.gz）')
rows = []
for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50', 'M3__x2', 'M4__x2', 'C_SEL__x2'):
    a = navs[n].round(4); b = nh[n].reindex(a.index)
    d = float((a - b).abs().max()); rows.append(dict(col=n, max_abs_diff_yuan=d, n_nan=int(b.isna().sum()), last_mine=float(a.iloc[-1]), last_theirs=float(b.iloc[-1])))
    print(f'  {n:10s} 最大差 {d:.4f} 元；期末 我 {a.iloc[-1]:,.0f}／研究員 {b.iloc[-1]:,.0f}')
for c in ('M3', 'M4'):
    for k, col in (('fs', 'stockfrac'), ('fe', 'e50frac')):
        d = float((res[c][k].round(4) - nh[f'{c}__{col}']).abs().max()); rows.append(dict(col=f'{c}__{col}', max_abs_diff_yuan=d))
        print(f'  {c}__{col} 最大差 {d:.2e}')
pd.DataFrame(rows).to_csv(HERE / 'recompute_nav_compare.csv', index=False)
# MIX-04 正式淨值（B3、B4 日判、C_SEL）
nm4 = pd.read_csv(M.AG / 'mix04/nav_main.csv.gz', usecols=['date', 'B3', 'B4', 'C_SEL'], parse_dates=['date']).set_index('date')
for n, c in (('B3_daily', 'B3'), ('B4_daily', 'B4'), ('C_SEL', 'C_SEL')):
    print(f'  {n} vs mix04/nav_main.{c}：最大差 {float((navs[n].round(4) - nm4[c].reindex(navs[n].index)).abs().max()):.4f} 元')

# ======================================================== 2 四段＋子期間統計 vs results_hist.json
print('== 2 統計表（年化 245 日／MDD／Sharpe；我 vs results_hist.json table）')
WALL = dict(M.WINS, s0812=('2008-01', '2012-12'), s1317=('2013-01', '2017-12'), s1822=('2018-01', '2022-12'), s23=('2023-01', '2026-10'))
trow = []; worst = 0.0
for n in navs:
    for w, ab in WALL.items():
        s = M.st(navs[n], *ab); t = R['table'][n][w]
        dc, dm, dsh = (s['cagr'] - t['cagr']) * 100, (s['mdd'] - t['mdd']) * 100, s['sharpe'] - t['sharpe']
        worst = max(worst, abs(dc), abs(dm), abs(dsh))
        trow.append(dict(name=n, win=w, cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], d_cagr_pp=dc, d_mdd_pp=dm, d_sharpe=dsh))
tb = pd.DataFrame(trow); tb.to_csv(HERE / 'recompute_table.csv', index=False)
print(f'  {len(tb)} 格（{len(navs)} 條 × 8 窗）最大絕對差（pp 或 Sharpe）{worst:.2e}')
f3 = lambda s: f"{s['cagr']*100:.2f}／{s['mdd']*100:.1f}／{s['sharpe']:.3f}"
for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50', 'M3__x2', 'M4__x2', 'C_SEL__x2'):
    print(f"  {n:10s} " + '｜'.join(f"{w} {f3(M.st(navs[n], *ab))}" for w, ab in M.WINS.items()))
sb = M.st(e50, *M.OOS)
print('  前後移／月中（樣本外）與 K1–K3：')
for c in ('M3', 'M4'):
    ok = []
    for k in ('sh-3', 'sh-2', 'sh-1', 'me', 'sh+1', 'sh+2', 'sh+3', 'mid'):
        n = c if k == 'me' else f'{c}__{k}'; s = M.st(navs[n], *M.OOS); kk = M.kchk(s, sb); a = all(kk.values())
        if k.startswith('sh'):
            ok.append(a)
        print(f"    {c} {k:5s} 樣本外 {f3(s)} 訓練 Sharpe {M.st(navs[n], *M.TRAIN)['sharpe']:.3f} K1–K3 {kk['K1']}/{kk['K2']}/{kk['K3']}")
    print(f'    {c} 前後移 6 版本 K1–K3 全過 {sum(ok)}/6')
for c in ('M3', 'M4'):
    s2 = M.st(navs[f'{c}__x2'], *M.OOS); k2 = M.kchk(s2, sb); s1 = M.st(navs[c], *M.OOS); k1 = M.kchk(s1, sb)
    print(f"  {c} 樣本外 K1 {k1['K1']} K2 {k1['K2']}（MDD 差 {(s1['mdd']-sb['mdd'])*100:.2f} 點）K3 {k1['K3']}｜×2 K4 {all(k2.values())}；DSR N4747 {M.st(navs[c], *M.OOS, nt=4747)['dsr']:.4f} N4759 {M.st(navs[c], *M.OOS, nt=4759)['dsr']:.4f}")
print('  子期間 K1–K3（對同期 0050）：')
for w in ('s0812', 's1317', 's1822', 's23'):
    b_ = M.st(e50, *WALL[w])
    print(f"    {w}：" + '；'.join(f"{n} {f3(M.st(navs[n], *WALL[w]))} {all(M.kchk(M.st(navs[n], *WALL[w]), b_).values())}" for n in ('M3', 'M4', 'C_SEL')) + f"；0050 {f3(b_)}")

# ======================================================== 3 切換、成本拆分（自寫 trade_report 口徑：窗口含基期日、ix＝之後各日）
print('== 3 切換次數與成本拆分（我 vs diag_switch_cost.csv）')
dc_ = pd.read_csv(MIX5 / 'diag_switch_cost.csv')
crow = []; mx = {}
for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'M3__x2', 'M4__x2'):
    r = res[n]
    for w, ab in WALL.items():
        nv = M.win(r['nav'], *ab); ix = nv.index[1:]; yrs = len(ix) / M.ANN; avg = float(nv.mean())
        sd = IDX[r['sw']['t'].to_numpy().astype(int)] if len(r['sw']) else pd.DatetimeIndex([])
        pa, pb = pd.Period(ab[0], 'M').start_time, pd.Period(ab[1], 'M').end_time
        ns = int(((sd >= pa) & (sd <= pb)).sum())
        kd = r['kind'].loc[ix]; cs = r['cost'].loc[ix]
        row = dict(name=n, window=w, n_switch=ns, switch_per_year=ns / yrs, cost_pp_per_year=float(cs.sum() / avg / yrs * 100),
                   switch_day_cost_pp_per_year=float(cs[kd == 1].sum() / avg / yrs * 100), quarter_day_cost_pp_per_year=float(cs[kd == 2].sum() / avg / yrs * 100),
                   turnover_per_year=float(r['buy'].loc[ix].sum() / avg / yrs), avg_stock_frac=float(r['fs'].loc[ix].mean()), avg_e50_frac=float(r['fe'].loc[ix].mean()),
                   avg_subcash_frac=float(r['fsc'].loc[ix].mean()), avg_freecash_frac=float(r['ffc'].loc[ix].mean()))
        th = dc_[(dc_.name == n) & (dc_.window == w)].iloc[0]
        for k in row:
            if k in ('name', 'window'):
                continue
            mx[k] = max(mx.get(k, 0.0), abs(float(row[k]) - float(th[k])))
        crow.append(row)
pd.DataFrame(crow).to_csv(HERE / 'recompute_switch_cost.csv', index=False)
print('  7 條 × 8 窗，各欄最大絕對差：' + '、'.join(f'{k} {v:.1e}' for k, v in mx.items()))
cc = pd.DataFrame(crow)
for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily'):
    x = cc[(cc.name == n)].set_index('window')
    print(f"  {n:9s} 切換次數 全期 {x.loc['full','n_switch']}（{x.loc['full','switch_per_year']:.1f}/年）樣本外 {x.loc['oos','n_switch']}（{x.loc['oos','switch_per_year']:.1f}/年）；"
          f"樣本外成本 {x.loc['oos','cost_pp_per_year']:.2f} pp（切換日 {x.loc['oos','switch_day_cost_pp_per_year']:.2f}、季換股 {x.loc['oos','quarter_day_cost_pp_per_year']:.2f}）")
# 切換只發生在判斷日的次一交易日
for n in ('M3', 'M4', 'M3__mid', 'M4__sh+2'):
    dk = 'me' if '__' not in n else n.split('__')[1]
    st_ = set(int(x) + 1 for x in DEC[dk])
    tt = res[n]['sw']['t'].astype(int).to_numpy()
    print(f'  {n}：切換 {len(tt)} 次，全部落在判斷日次一交易日 {bool(all(t in st_ for t in tt))}')
dsw = pd.read_csv(MIX5 / 'diag_switches.csv')
for c in ('M3', 'M4'):
    a = res[c]['sw']['t'].astype(int).to_numpy(); b = dsw[dsw.cell == c]['t'].to_numpy()
    print(f'  {c} 切換日逐筆與 diag_switches.csv 相同 {bool(len(a) == len(b) and (a == b).all())}（{len(a)} 筆）')

# ======================================================== 4 逐年
print('== 4 逐年報酬（我 vs diag_yearly.csv）')
dy = pd.read_csv(MIX5 / 'diag_yearly.csv').set_index('year')
mxy = 0.0
for n in ('M3', 'M4', 'C_SEL', 'B3_daily', 'B4_daily', 'E50'):
    y = navs[n].groupby(navs[n].index.year).last(); y = pd.concat([pd.Series([navs[n].iloc[0]], index=[2007]), y[y.index > 2007]])
    yr = y.pct_change().dropna()
    mxy = max(mxy, float((yr - dy[n].reindex(yr.index)).abs().max()))
print(f'  2008～2026 × 6 條 最大差 {mxy:.1e}')

# ======================================================== 5 落後（自寫；PREREG D7）
print('== 5 落後天數（自寫 zigzag＋月底判定；我 vs diag_lag_swings.csv）')
dset = set(int(x) for x in ME)
lrow = []
for thr in (0.20, 0.10):
    piv = [(i + t0, k) for i, k in M.zz(E[t0:], thr)]
    for (a, ka), (b, kb) in zip(piv[:-1], piv[1:]):
        if ka != 'T' or kb != 'P':
            continue
        row = dict(thr=thr, trough=a, peak=b)
        for nm, need in (('d', False), ('m', True)):
            det = next((t for t in range(a, b + 1) if g[t] == 0 and (not need or t in dset)), None)
            ser = h if need else g
            if ser[b] == 0:
                x = next((t for t in range(b, Tn) if g[t] != 0 and (not need or t in dset)), None)
            else:
                lb = next((t for t in range(b, a - 1, -1) if ser[t] == 0), None); x = lb + 1 if lb is not None else None
            row.update({f'{nm}_detect': det, f'{nm}_entry_lag': None if det is None else det - a, f'{nm}_missed': None if det is None else E[det] / E[a] - 1,
                        f'{nm}_exit': x, f'{nm}_exit_lag': None if x is None else x - b, f'{nm}_giveback': None if x is None else E[x] / E[b] - 1})
        lrow.append(row)
lg = pd.DataFrame(lrow); lg.to_csv(HERE / 'recompute_lag_swings.csv', index=False)
dl = pd.read_csv(MIX5 / 'diag_lag_swings.csv')
for thr in (0.20, 0.10):
    a = lg[np.isclose(lg.thr, thr)].reset_index(drop=True); b = dl[np.isclose(dl.thr, thr)].reset_index(drop=True)
    same = len(a) == len(b) and all((a[c].fillna(-999).to_numpy().astype(float) == b[c].fillna(-999).to_numpy().astype(float)).all()
                                    for c in ('trough', 'peak', 'd_detect', 'm_detect', 'd_exit', 'm_exit', 'd_entry_lag', 'm_entry_lag', 'd_exit_lag', 'm_exit_lag'))
    print(f"  {int(thr*100)}%：{len(a)} 段（研究員 {len(b)}）逐段相同 {same}；月底判 落後 平均 {a.m_entry_lag.mean():.1f}／中位 {a.m_entry_lag.median():.1f}、錯過 {a.m_missed.mean()*100:.1f}%；"
          f"日判 {a.d_entry_lag.mean():.1f}／{a.d_entry_lag.median():.1f}、{a.d_missed.mean()*100:.1f}%；出場 月底 {a.m_exit_lag.mean():.1f} 日 回吐 {a.m_giveback.mean()*100:.1f}%；日 {a.d_exit_lag.mean():.1f} 日 {a.d_giveback.mean()*100:.1f}%；"
          f"未判定 日 {int(a.d_detect.isna().sum())} 月底 {int(a.m_detect.isna().sum())}")
    if thr == 0.20:
        for _, r in a.iterrows():
            dd = lambda t: str(IDX[int(t)].date())
            print(f"    {dd(r.trough)}→{dd(r.peak)}：月底判 {dd(r.m_detect)}（{int(r.m_entry_lag)}）離場 {dd(r.m_exit)}（{int(r.m_exit_lag)}）")
        a2 = a.iloc[1:-1]
        print(f'    去掉期初段（2008-01）與 2024-08 洗盤段後 5 段：月底判落後 平均 {a2.m_entry_lag.mean():.1f} 日、錯過 {a2.m_missed.mean()*100:.1f}%（日判 {a2.d_entry_lag.mean():.1f}、{a2.d_missed.mean()*100:.1f}%）')


# 2025-04-09 底部（未被 20% 回檔確認，不在波段表內）
tb_ = int(np.where(IDX == pd.Timestamp('2025-04-09'))[0][0])
dd_ = next(t for t in range(tb_, Tn) if g[t] == 0); dm_ = next(t for t in range(tb_, Tn) if g[t] == 0 and t in dset)
print(f'  2025-04-09 底部：日判 {IDX[dd_].date()}（{dd_-tb_} 日、錯過 {(E[dd_]/E[tb_]-1)*100:.1f}%）；月底判 {IDX[dm_].date()}（{dm_-tb_} 日、錯過 {(E[dm_]/E[tb_]-1)*100:.1f}%）')
print(f'  h 改變次數：t0（2007-12-31）以後 {int((np.diff(h[t0:]) != 0).sum())}；含 2007 年（研究員 run_log「全期 73 次」口徑）{int((np.diff(h) != 0).sum())}；日判 t0 後 {int((np.diff(g[t0:]) != 0).sum())}')


# 遲滯（自寫）
def stale(a_, b_):
    frac = float((g[a_:b_ + 1] != h[a_:b_ + 1]).mean()); lags = []; never = 0; rest = 0
    for t in range(max(a_, 1), b_ + 1):
        if g[t] == g[t - 1]:
            continue
        v = g[t]
        if h[t] == v:
            rest += 1; continue
        s = t
        while s < Tn and g[s] == v and h[s] != v:
            s += 1
        if s < Tn and g[s] == v and h[s] == v:
            lags.append(s - t)
        else:
            never += 1
    return dict(frac_diff=frac, n_changes=len(lags) + never, n_reflected=len(lags), n_never=never, n_restored=rest,
                lag_mean=float(np.mean(lags)) if lags else None, lag_median=float(np.median(lags)) if lags else None)


def wpos(ab):
    a_ = int(np.searchsorted(IDX.values, np.datetime64(pd.Period(ab[0], 'M').start_time)))
    b_ = int(np.searchsorted(IDX.values, np.datetime64(pd.Period(ab[1], 'M').end_time), 'right')) - 1
    return a_, b_


mxs = 0.0
for w, ab in WALL.items():
    s = stale(*wpos(ab)); t = R['staleness'][w]
    for k in s:
        if s[k] is not None and t.get(k) is not None:
            mxs = max(mxs, abs(float(s[k]) - float(t[k])))
s = stale(*wpos(M.FULL))
print(f"  遲滯 8 窗 各欄最大差 {mxs:.2e}；全期 g≠h {s['frac_diff']:.3f}、需跟上 {s['n_changes']}（反映 {s['n_reflected']}、從未反映 {s['n_never']}）、翻回 {s['n_restored']}、平均 {s['lag_mean']:.2f}／中位 {s['lag_median']}")

# ======================================================== 6 D8：0050 含息檔本身的列 vs 引擎向前帶
print('== 6 D8（自寫）：含息檔本身列算月底環境 vs 引擎（向前帶到市場日曆）')
ef = pd.read_csv(M.E50_FILE, parse_dates=['date']).dropna(subset=['adj']).drop_duplicates('date', keep='last').set_index('date')['adj'].sort_index()
gf = pd.Series(M.regime(ef.to_numpy()), index=ef.index)
nd = 0; nlast = 0; dlist = []
for t in ME[ME >= t0]:
    p = per[t]; x = gf[gf.index.to_period('M') == p]
    if x.index[-1] != IDX[t]:
        nlast += 1
    if int(x.iloc[-1]) != int(g[t]):
        nd += 1; dlist.append(str(IDX[t].date()))
print(f'  {int((ME >= t0).sum())} 個月底：環境不同 {nd} {dlist}；檔案該月最後列≠市場日曆月底 {nlast}')
print(f"  與研究員 d8 {R['d8']} 一致 {nd == R['d8']['n_diff'] and nlast == R['d8']['n_file_last_ne_month_end']}")
for d in ('2026-09-30', '2026-10-30', '2026-11-20'):
    tt = ef.index.get_loc(pd.Timestamp(d)); xx = ef.iloc[:tt + 1].to_numpy()
    ma = xx[-200:].mean(); r60 = xx[-1] / xx[-61] - 1
    print(f'  D9 {d}：含息 {xx[-1]:.4f} 200 日均 {ma:.4f} 60 日報酬 {r60*100:+.2f}% → {["bull","range","bear"][int(gf.iloc[tt])]}')
print(f"  研究員 now：{R['now']}")
# 0050 停牌月（2025-06）：檔案列 vs 市場日曆
print(f"  0050 含息檔缺的市場日（2008 起）：{[str(d.date()) for d in IDX[(~D['EOK']) & (IDX >= '2008-01-01')]]}")

# ======================================================== 7 無前視：截點擾動（自寫引擎）
print('== 7 無前視擾動：截點之後的股價、0050 收盤／開盤全部擾動 → 截點收盤以前淨值與 h 應不變')
rng = np.random.default_rng(51)
prow = []
for cut in ('2011-06-30', '2016-03-31', '2020-03-10', '2022-04-29', '2024-08-02'):
    tc = int(np.where(IDX == pd.Timestamp(cut))[0][0])
    D2 = dict(D)
    for k in ('O', 'C'):
        A = D[k].copy(); A[tc + 1:] *= rng.uniform(0.8, 1.2, A[tc + 1:].shape); D2[k] = A
    E2 = E.copy(); E2[tc + 1:] *= np.exp(np.cumsum(rng.normal(0, 0.03, Tn - tc - 1))); D2['E50'] = E2
    EO2 = EO.copy(); EO2[tc + 1:] = E2[tc:-1] * (1 + rng.normal(0, .01, Tn - tc - 1))
    g2 = M.regime(E2)
    nxt = int(ME[ME > tc][0])
    is_me = tc in set(ME.tolist())
    h2 = np.full(Tn, 1, int); cur = 1; s_ = set(ME.tolist())
    for t in range(Tn):
        if t in s_:
            cur = int(g2[t])
        h2[t] = cur
    for n, c in (('M3', 'M3'), ('M4', 'M4')):
        a = M.mix04(D2, F, CELL[c], g2, EO2, decide=set(ME.tolist()))['nav']; b = navs[n]; k = tc - t0
        d0 = float((a.iloc[:k + 1] - b.iloc[:k + 1]).abs().max()); d1 = float(abs(a.iloc[k + 1] - b.iloc[k + 1]))
        prow.append(dict(cut=cut, cell=n, is_month_end=is_me, pre_cut_maxdiff=d0, day1_diff=d1))
        print(f'  {cut}（月底 {is_me}）{n}：截點以前最大差 {d0:.2e} 元；截點後第 1 日差 {d1:,.0f} 元')
    print(f'    h 截點以前相同 {bool(np.array_equal(h2[:tc+1], h[:tc+1]))}；h 到下一個月底前一日（{IDX[nxt-1].date()}）都相同 {bool(np.array_equal(h2[:nxt], h[:nxt]))}')
# 只改「月底當日」收盤：h 當日起改變，但當日收盤淨值不變（次日開盤才執行）
for cut in ('2020-02-27', '2018-09-28'):
    tc = int(np.where(IDX == pd.Timestamp(cut))[0][0]); assert tc in set(ME.tolist())
    D2 = dict(D); E2 = E.copy(); E2[tc] *= 0.70; D2['E50'] = E2
    g2 = M.regime(E2)
    for c in ('M3', 'M4'):
        a = M.mix04(D2, F, CELL[c], g2, EO, decide=set(ME.tolist()))
        k = tc - t0
        print(f"  月底當日 {cut} 含息收盤 ×0.7（{c}）：g 當日 {g[tc]}→{g2[tc]}；當日收盤以前淨值最大差 {float((a['nav'].iloc[:k+1]-navs[c].iloc[:k+1]).abs().max()):.2e}；"
              f"次日第 1 日差 {float(abs(a['nav'].iloc[k+1]-navs[c].iloc[k+1])):,.0f} 元；次日目標環境 {int(a['g'].iloc[k+1])} vs 原 {int(res[c]['g'].iloc[k+1])}")
pd.DataFrame(prow).to_csv(HERE / 'lookahead_perturb.csv', index=False)

# ======================================================== 8 FINDINGS 關鍵數字抽查
print('== 8 FINDINGS 關鍵數字（第二、三節表）抽查')
txt = (MIX5 / 'FINDINGS.txt').read_text()
chk = []
def put(tag, val, s):
    chk.append(dict(item=tag, findings=val, mine=s, ok=val == s))
mapn = {'| M3 月底判': 'M3', '| M4 月底判': 'M4', '| C_SEL 一直持有選股': 'C_SEL', '| B3 日判': 'B3_daily', '| B4 日判': 'B4_daily', '| 0050 含息': 'E50'}
for l in txt.splitlines():
    for k, n in mapn.items():
        if l.startswith(k):
            cells = [c.strip() for c in l.strip('|').split('|')][1:5]
            if len(cells) < 4 or any(c.count('／') != 2 for c in cells):
                continue          # 只核第二節四段表（第三節切換表同樣以「| M3 月底判」開頭）
            for w, c in zip(('train', 'tune', 'oos', 'full'), cells):
                s = M.st(navs[n], *M.WINS[w]); mine = f"{s['cagr']*100:.2f}／{s['mdd']*100:.1f}／{s['sharpe']:.3f}".replace('-', '−')
                put(f'{n} {w}', c, mine)
shl = {'| 月底前 3 日': 'sh-3', '| 月底前 2 日': 'sh-2', '| 月底前 1 日': 'sh-1', '| 下月第 1 日': 'sh+1', '| 下月第 2 日': 'sh+2', '| 下月第 3 日': 'sh+3', '| 月中': 'mid', '| 月底、成本×2': 'x2'}
for l in txt.splitlines():
    for k, v in shl.items():
        if l.startswith(k):
            cells = [c.strip() for c in l.strip('|').split('|')]
            for c, col in (('M3', 1), ('M4', 3)):
                s = M.st(navs[f'{c}__{v}'], *M.OOS); mine = f"{s['cagr']*100:.2f}／{s['mdd']*100:.1f}／{s['sharpe']:.3f}".replace('-', '−')
                put(f'{c} {v} oos', cells[col], mine)
subl = {'| 2008-01～2012-12': 's0812', '| 2013-01～2017-12': 's1317', '| 2018-01～2022-12': 's1822', '| 2023-01～2026-10': 's23'}
for l in txt.splitlines():
    for k, w in subl.items():
        if l.startswith(k):
            cells = [c.strip() for c in l.strip('|').split('|')]
            for n, col in (('M3', 1), ('M4', 2), ('C_SEL', 3), ('E50', 4)):
                s = M.st(navs[n], *WALL[w]); mine = f"{s['cagr']*100:.2f}／{s['mdd']*100:.1f}／{s['sharpe']:.3f}".replace('-', '−')
                put(f'{n} {w}', cells[col], mine)
ck = pd.DataFrame(chk); ck.to_csv(HERE / 'findings_check.csv', index=False)
print(f'  {len(ck)} 項，不符 {int((~ck.ok).sum())}')
for _, r in ck[~ck.ok].iterrows():
    print('   不符', r['item'], r['findings'], '我', r['mine'])
print('  產出 sha256 前 16 碼（對 FINDINGS 開頭）：' + '、'.join(f"{f} {hashlib.sha256((MIX5/f).read_bytes()).hexdigest()[:16]}" for f in
      ('results_hist.json', 'nav_hist.csv.gz', 'diag_shift_mid_x2.csv', 'diag_subperiods.csv', 'diag_switch_cost.csv', 'diag_lag_swings.csv', 'diag_yearly.csv', 'diag_switches.csv', 'diag_d8_monthend_compare.csv')))
print(f'完成 {time.time()-T_:.1f} 秒')
