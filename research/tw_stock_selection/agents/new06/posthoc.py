#!/usr/bin/env python3
"""NEW-06 事後分析（正式執行之後才寫，不屬 PREREG、不改判定；只描述）。一律 python3 -I -B。
(1) 獨立重算：不用 mlib 的引擎與訊號函式，直接讀原始檔，用另一種寫法（月表→日權重→日報酬）重算 GAPUP 嚴成本淨值，對照 nav_main.csv.gz。
(2) 敏感度（選中格 GAPUP 的鄰近設定；事後、計入試驗數由總監決定）：資料落後 3 個月；期底版貨幣資料；比較窗 2／4／6 個月；執行日每月第 1／5／10 個交易日。
(3) 訊號時間表：GAPUP 每次切換的執行日、使用的資料月、gap(L)、gap(L−3)。
用法：python3 -I -B posthoc.py | tee -a run_log.txt  → posthoc.json"""
import sys, json, gzip
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import mlib as M

out = {}
# ---------------- (1) 獨立重算
e = pd.read_csv(M.E50_SPLICED, parse_dates=['date']).set_index('date')['adj'].sort_index()
e = e[(e.index >= '2007-12-31') & (e.index <= '2026-10-22')]
a = pd.read_csv(M.MONEY_FILE, dtype=str, encoding='utf-8-sig')
c1 = [c for c in a.columns if 'Ｍ１Ｂ-年增率' in c][0]; c2 = [c for c in a.columns if 'Ｍ２-年增率' in c][0]
mm = pd.DataFrame({'p': pd.PeriodIndex(a.iloc[:, 0].str.replace('M', '-'), freq='M'),
                   'g': pd.to_numeric(a[c1], errors='coerce') - pd.to_numeric(a[c2], errors='coerce')}).set_index('p')['g']
dep = pd.read_csv(M.DEPOSIT_FILE, encoding='utf-8-sig'); dep = dep[dep['銀行'] == '第一銀行']
dp = pd.Series(dep['定存利率-一個月-機動'].values, index=pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in dep['年月']]))
days = e.index; per = days.to_period('M')
rate = dp.reindex(pd.period_range(dp.index.min(), per.max(), freq='M')).ffill().reindex(per).values / 100
cash_r = (1 + rate) ** (1 / 245) - 1
# 執行日：首日＋每月第 2 個交易日
pos_in_month = pd.Series(1, index=days).groupby(per).cumsum().values
is_exec = (pos_in_month == 2); is_exec[0] = True
w = 0.0; tgt_prev = None; ve = 0.0; vc = 1e7; nav = []
fee = 0.001425 * 0.28
for i, d in enumerate(days):
    if i > 0:
        ve *= e.iloc[i] / e.iloc[i - 1]; vc *= 1 + cash_r[i]
    if is_exec[i]:
        L = per[i] - 2
        tgt = 1.0 if mm.get(L, np.nan) > mm.get(L - 3, np.nan) else 0.0
        if tgt != tgt_prev:
            v = ve + vc
            if tgt == 1.0:
                x = vc / (1 + fee + 0.001)
                if fee * x < 20: x = (vc - 20) / 1.001
                ve += x; vc = 0.0 if abs(vc - x - max(fee * x, 20) - 0.001 * x) < 1e-6 else vc - x - max(fee * x, 20) - 0.001 * x
            else:
                x = ve; cst = max(fee * x, 20) + 0.002 * x; vc += x - cst; ve = 0.0
            tgt_prev = tgt
    nav.append(ve + vc)
ind = pd.Series(nav, index=days)
nm = pd.read_csv(HERE / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')['GAPUP']
diff = (ind - nm.reindex(days)).abs()
out['independent'] = dict(max_abs_diff_ntd=float(diff.max()), final_independent=float(ind.iloc[-1]), final_main=float(nm.iloc[-1]),
                          valid=M.win(ind, *M.VALID), full=M.win(ind, *M.FULL))
print(f'(1) 獨立重算 GAPUP：與正式淨值最大差 {diff.max():.4f} 元（淨值四捨五入到 0.0001）；終值 {ind.iloc[-1]:,.0f} vs {nm.iloc[-1]:,.0f}')

# ---------------- (2) 敏感度
D = M.load_real(); IDX = D['IDX']; t0 = M.t0_index(IDX)
e50 = M.e50_nav(D, t0=t0)
ev = M.win(e50, *M.VALID)
orig = dict(lag=M.LAG_MONTHS, nth=M.EXEC_NTH, money=D['MONEY'])
def gapk(kwin):
    def f(money, kind, month):
        L = month - M.LAG_MONTHS
        g = lambda p: (money.at[p, 'm1b_yoy'] - money.at[p, 'm2_yoy']) if p in money.index else np.nan
        x, y = g(L), g(L - kwin)
        return None if not (np.isfinite(x) and np.isfinite(y)) else int(x > y)
    return f
variants = {'LAG3': dict(lag=3), 'EOP': dict(money='eop'), 'WIN2': dict(win=2), 'WIN4': dict(win=4), 'WIN6': dict(win=6),
            'EXEC1': dict(nth=1), 'EXEC5': dict(nth=5), 'EXEC10': dict(nth=10)}
sens = {}
orig_ms = M.money_signal
for vn, cfg in variants.items():
    M.LAG_MONTHS = cfg.get('lag', orig['lag']); M.EXEC_NTH = cfg.get('nth', orig['nth'])
    D['MONEY'] = M.read_money(M.MONEY_FILE_EOP) if cfg.get('money') == 'eop' else orig['money']
    if 'win' in cfg:
        M.money_signal = gapk(cfg['win'])
    nav, wd, lg, cs = M.simulate(D, 'gapup', 0.0, cost='strict', t0=t0)
    navx2 = M.simulate(D, 'gapup', 0.0, cost='x2', t0=t0)[0]
    M.money_signal = orig_ms; M.LAG_MONTHS = orig['lag']; M.EXEC_NTH = orig['nth']; D['MONEY'] = orig['money']
    r = {p: M.win(nav, *ab, 4548) for p, ab in {'train': M.TRAIN, 'valid': M.VALID, 'full': M.FULL}.items()}
    rx = M.win(navx2, *M.VALID, 4548)
    k = dict(K1=r['valid']['sharpe'] > ev['sharpe'], K2=r['valid']['maxDD'] >= ev['maxDD'] + 0.10, K3=r['valid']['CAGR'] >= ev['CAGR'] - 0.05,
             K4=(rx['sharpe'] > ev['sharpe'] and rx['maxDD'] >= ev['maxDD'] + 0.10 and rx['CAGR'] >= ev['CAGR'] - 0.05))
    sens[vn] = dict(res=r, x2_valid=rx, K=k, n_switch=int(lg['prev'].notna().sum()), bears=M.bears(nav))
    print(f'(2) {vn:7s} 訓練 {r["train"]["CAGR"]*100:6.2f}%/Sh {r["train"]["sharpe"]:.3f}/MDD {r["train"]["maxDD"]*100:6.2f}% | 驗證 {r["valid"]["CAGR"]*100:6.2f}%/Sh {r["valid"]["sharpe"]:.3f}/MDD {r["valid"]["maxDD"]*100:6.2f}% '
          f'| 全期 {r["full"]["CAGR"]*100:6.2f}%/Sh {r["full"]["sharpe"]:.3f}/MDD {r["full"]["maxDD"]*100:6.2f}% | K1-4 {[int(v) for v in k.values()]} 切換 {sens[vn]["n_switch"]}')
out['sensitivity'] = sens
# ---------------- (3) 訊號時間表
tg = M.targets(D, 'gapup', 0.0, t0); mon = pd.PeriodIndex(IDX, freq='M'); prev = None; tl = []
g = D['MONEY']['m1b_yoy'] - D['MONEY']['m2_yoy']
for t in sorted(tg):
    wv = tg[t][0]
    if wv != prev:
        L = mon[t] - 2
        tl.append(dict(exec=str(IDX[t].date()), target=wv, data_month=str(L), gap_L=float(g[L]), gap_L3=float(g[L - 3])))
        prev = wv
out['gapup_timeline'] = tl
for x in tl:
    print(f'(3) {x["exec"]} → {"0050" if x["target"] == 1 else "定存"}  資料月 {x["data_month"]} gap {x["gap_L"]:+.2f} vs 3 月前 {x["gap_L3"]:+.2f}')
# 缺口離 0050 走勢的關係（描述）：gap 變化與過去 0050 報酬的相關
(HERE / 'posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print('posthoc 完成')
