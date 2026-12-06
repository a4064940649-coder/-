#!/usr/bin/env python3
"""NEW-06R 執行前自檢（PREREG 第七節）：只算訊號（目標權重），不算任何報酬。一律 python3 -I -B。
用 EF15（日平均修正值）、EF17（月底數，NEW-06 實際）、初值表三種貨幣資料，對 7 個貨幣格算 227 個執行日的目標；
GAPUP：EF15 切換次數須＝38；EF15 vs EF17 不同的執行日須＝24（訓練 16、驗證 8）且日期集合＝COVERAGE 第三節（gapup_signal_init_vs_revised.csv）；
EF15 vs 初值版須 0 個不同。任一不符 → exit 1（不得做正式執行）。輸出 precheck.json。
用法：python3 -I -B precheck_signals.py | tee -a run_log.txt"""
import sys, json, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pandas as pd
import mlib as M

EF17 = M.CBC / '6024_貨幣總計數' / 'EF17M01.csv.gz'
COV = M.RAW / 'ext_macro_vintage' / 'gapup_signal_init_vs_revised.csv'
print(f'[{time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())} UTC] NEW-06R precheck_signals 開始（只算訊號）')
IDX = M.load_e50().loc[:M.END].index           # 只用日期，不用價格
t0 = M.t0_index(IDX)
base = dict(IDX=IDX, E50=None, POL=M.read_policy())
srcs = {'EF15': M.read_money(), 'EF17': M.read_money(EF17), 'INIT': M.read_money_vintage()}
money_cells = {k: v for k, v in M.CELLS.items() if v[0] != 'rate12'}
def seg(d):
    if d <= pd.Timestamp('2007-12-31'):
        return 't0'
    return 'train' if d <= pd.Timestamp('2019-03-31') else 'valid'
tg = {}
for s, mon in srcs.items():
    D = dict(base, MONEY=mon)
    tg[s] = {nm: M.targets(D, kind, offw, t0) for nm, (kind, offw) in money_cells.items()}
ex = sorted(tg['EF15']['GAPUP'])
out = dict(n_exec=len(ex), cells={})
def nsw(d):
    w = [d[t][0] for t in sorted(d)]
    return sum(1 for i in range(1, len(w)) if w[i] != w[i - 1])
for nm in money_cells:
    r = {s: dict(n_switch=nsw(tg[s][nm])) for s in srcs}
    for a, b in [('EF15', 'EF17'), ('EF15', 'INIT')]:
        diff = [t for t in ex if tg[a][nm][t][0] != tg[b][nm][t][0]]
        r[f'{a}_vs_{b}'] = dict(n=len(diff), train=sum(seg(IDX[t]) == 'train' for t in diff), valid=sum(seg(IDX[t]) == 'valid' for t in diff),
                                dates=[str(IDX[t].date()) for t in diff])
    out['cells'][nm] = r
    print(f'{nm:9s} 切換 EF15 {r["EF15"]["n_switch"]:3d} EF17 {r["EF17"]["n_switch"]:3d} 初值 {r["INIT"]["n_switch"]:3d} | '
          f'EF15≠EF17 {r["EF15_vs_EF17"]["n"]:3d}（訓 {r["EF15_vs_EF17"]["train"]}／驗 {r["EF15_vs_EF17"]["valid"]}） | '
          f'EF15≠初值 {r["EF15_vs_INIT"]["n"]:3d}（訓 {r["EF15_vs_INIT"]["train"]}／驗 {r["EF15_vs_INIT"]["valid"]}） {r["EF15_vs_INIT"]["dates"]}')
cov = pd.read_csv(COV, dtype=str)
cov_flip = set(cov.loc[cov['flip_avg_rev_vs_asrun'] == '1', 'exec_date'])
cov_dates = set(cov['exec_date'])
g = out['cells']['GAPUP']
mine = set(g['EF15_vs_EF17']['dates'])
my_dates = {str(IDX[t].date()) for t in ex}
# 逐日 EF15 訊號與 COVERAGE signal_avg_rev 比對
cs = dict(zip(cov['exec_date'], cov['signal_avg_rev']))
sig_mis = [str(IDX[t].date()) for t in ex if str(int(tg['EF15']['GAPUP'][t][0])) != cs.get(str(IDX[t].date()))]
checks = {
    '執行日 227 個且與 COVERAGE 相同': len(ex) == 227 and my_dates == cov_dates,
    'GAPUP EF15 切換＝38': g['EF15']['n_switch'] == 38,
    'GAPUP EF17 切換＝44（NEW-06 實際）': g['EF17']['n_switch'] == 44,
    'GAPUP EF15≠EF17＝24（訓 16／驗 8）': (g['EF15_vs_EF17']['n'], g['EF15_vs_EF17']['train'], g['EF15_vs_EF17']['valid']) == (24, 16, 8),
    'GAPUP 不同日期集合＝COVERAGE 第三節': mine == cov_flip,
    'GAPUP EF15 逐日訊號＝COVERAGE signal_avg_rev': len(sig_mis) == 0,
    'GAPUP EF15≠初值＝0': g['EF15_vs_INIT']['n'] == 0,
}
out['checks'] = checks; out['gapup_signal_mismatch_vs_coverage'] = sig_mis
for k, v in checks.items():
    print(f'  [{"OK" if v else "不符"}] {k}')
ok = all(checks.values())
out['all_ok'] = ok
(HERE / 'precheck.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print('自檢', '全部通過' if ok else '有不符 → 停止，不做正式執行')
sys.exit(0 if ok else 1)
