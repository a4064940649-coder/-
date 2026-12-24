#!/usr/bin/env python3
"""recheck.py navs 模式對齊 R2008-FULL PREREG（定版 70b1846c…；v3 f8e60b88… 內容相同另加 MON V2 口徑句）的自測：亂數淨值，不讀任何本題結果。
用法：python3 -I -B selftest_full.py <research> <scratch_dir>"""
import sys, os, json, math, hashlib, importlib.util
import numpy as np, pandas as pd

RS, SD = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('rc', os.path.join(HERE, 'recheck.py')); RC = importlib.util.module_from_spec(spec); spec.loader.exec_module(RC)
sys.path.insert(0, os.path.join(RS, 'benchmark')); import benchlib as BL
START, END = '2008-01-02', '2026-10-22'
D = BL.Data(start=START)
idx = pd.DatetimeIndex(D.IDX); idx = idx[(idx >= START) & (idx <= END)]
rng = np.random.default_rng(20261225)
rows = []
for k, cell in enumerate(RC.CELLS):
    mu = 0.0002 + 0.00002 * k
    for c, h in RC.ALLP:
        r = rng.normal(mu, 0.016, len(idx) - 1)
        nav = np.r_[c * 1e4, c * 1e4 * np.exp(np.cumsum(r))]
        rows += [(cell, c, h, d, v) for d, v in zip(idx, nav)]
navs = pd.DataFrame(rows, columns=['cell', 'cap', 'shift', 'date', 'nav'])
nf = os.path.join(SD, 'rand_navs.csv.gz'); navs.to_csv(nf, index=False)
cap = {g: bool(i % 7 == 0) for i, g in enumerate(RC.CELLS)}
cf = os.path.join(SD, 'rand_cap.json'); json.dump(cap, open(cf, 'w'))
out = {}
for q in ('half', 'half_ceil'):
    o = os.path.join(SD, f'rand_{q}.json'); t = os.path.join(SD, f'rand_{q}_table.csv')
    out[q] = (RC.mode_navs(RS, nf, cf, o, START, END, q, 0, t), o, t)
res, of, tf = out['half']
chk = {}
# 1 年化與回撤：直接公式
g = navs[(navs.cell == 'G05') & (navs.cap == 200) & (navs['shift'] == 0)].set_index('date')['nav']
n = len(g) - 1
chk['cagr245'] = abs(res['report']['G05']['main']['cagr245'] - ((g.iloc[-1] / g.iloc[0]) ** (245 / n) - 1)) < 1e-12
chk['cagr_cal'] = abs(res['report']['G05']['main']['cagr_cal'] - ((g.iloc[-1] / g.iloc[0]) ** (365.25 / (g.index[-1] - g.index[0]).days) - 1)) < 1e-12
lr = np.log(g / g.shift(1)).dropna()
chk['sharpe'] = abs(res['report']['G05']['main']['sharpe'] - lr.mean() / lr.std(ddof=1) * math.sqrt(245)) < 1e-12
chk['mdd'] = abs(res['report']['G05']['main']['mdd'] - float((g / g.cummax() - 1).min())) < 1e-12
# 2 逐年報酬連乘＝全期；19 個曆年
y = res['report']['G05']['yearly_main']
chk['yearly_19'] = sorted(y) == list(range(2008, 2027))
chk['yearly_prod'] = abs(np.prod([1 + v for v in y.values()]) - g.iloc[-1] / g.iloc[0]) < 1e-9
# 3 三段年化回推總倍數
s3 = res['report']['G05']['seg3_cagr245_main']
n1 = int((g.index <= '2012-12-31').sum()) - 1; n2 = int(((g.index > '2012-12-31') & (g.index <= '2018-12-31')).sum()); n3 = int((g.index > '2018-12-31').sum())
chk['seg3_days'] = n1 + n2 + n3 == n
chk['seg3_compound'] = abs((1 + s3['2008～2012']) ** (n1 / 245) * (1 + s3['2013～2018']) ** (n2 / 245) * (1 + s3['2019～2026']) ** (n3 / 245) - g.iloc[-1] / g.iloc[0]) < 1e-9
# 4 Q4 前後半：日數相加＝全期報酬日數；前半 s 由獨立算法重算
sp = res['report']['G05']['q4_split']
chk['half_days'] = sp['first'][2] + sp['second'][2] == sp['n_days'] == n and sp['first'][2] == n // 2
spc = out['half_ceil'][0]['report']['G05']['q4_split']; chk['half_ceil_days'] = spc['first'][2] == (n + 1) // 2
sig = res['report']['G05']['sigma_star']
bn = BL.b_vol(D, sig)['nav'].loc[START:END].reindex(g.index, method='ffill'); rb = np.log(bn / bn.shift(1)).dropna()
dd = (lr - rb).dropna(); h1 = dd.iloc[: n // 2]; s1 = h1.mean() / h1.std(ddof=1) * math.sqrt(245)
chk['q4_first_main_path'] = abs(res['report']['G05']['paths']['200萬|+0']['s'] - dd.mean() / dd.std(ddof=1) * math.sqrt(245)) < 1e-12
ps = [RC.K8.info_ratio(((np.log(x / x.shift(1)).dropna()) - rb).dropna().iloc[: n // 2])
      for x in [navs[(navs.cell == 'G05') & (navs.cap == c) & (navs['shift'] == h)].set_index('date')['nav'] for c, h in RC.JUDGE]]
chk['q4_first_median'] = abs(res['cells']['G05']['q4a'] - float(np.median(ps))) < 1e-12
# 5 Q 旗標依定義
T = res['cells']
chk['Q_flags'] = all(T[c]['Q4'] == (T[c]['q4a'] > 0 and T[c]['q4b'] > 0) and T[c]['Q5'] == (not cap[c]) and T[c]['Q1'] == (T[c]['s'] > 0 and T[c]['n_pos'] >= 9) for c in T)
# 6 0050 列＝benchlib b_0050（無成本）；B-VOL(G01) 列
e = BL.b_0050(D, cost_mult=0.0)['nav'].loc[START:END].reindex(g.index, method='ffill')
chk['e50_row'] = abs(res['controls']['0050']['cagr245'] - RC.cagr245(e.to_numpy())) < 1e-12
chk['vs_0050'] = abs(res['report']['G05']['vs_0050']['cagr245'] - (res['report']['G05']['main']['cagr245'] - RC.cagr245(e.to_numpy()))) < 1e-12
# 7 利率＝0：基準變弱，s 應不低於主口徑（亂數下逐格檢查方向，只作合理性）
chk['rate0_direction_n'] = int(sum(res['report'][c]['rate0']['s_median'] >= T[c]['s'] for c in T))
# 8 表格欄位齊全
tab = pd.read_csv(tf)
need = ['cagr245', 'cagr_cal', 'mdd', 'sharpe', 'vs_0050_cagr245', 'vs_bvol_cagr245', 'bvol_cagr245', 'bvol_mdd', 's', 's_tilde', 'Q1', 'Q2', 'Q3', 'Q4', 'Q5'] + [f'y{y}' for y in range(2008, 2027)]
chk['table_cols'] = all(c in tab.columns for c in need) and len(tab) == 38
# 9 可重現：再跑一次雜湊相同
o2 = os.path.join(SD, 'rand_half_2.json'); RC.mode_navs(RS, nf, cf, o2, START, END, 'half', 0, None)
chk['deterministic'] = hashlib.sha256(open(of, 'rb').read()).hexdigest() == hashlib.sha256(open(o2, 'rb').read()).hexdigest()
# 10 half 與 half_ceil 的 Q4 判定差異格數（只報）
chk['q4_half_vs_ceil_diff_cells'] = int(sum(out['half'][0]['cells'][c]['Q4'] != out['half_ceil'][0]['cells'][c]['Q4'] for c in T))
chk = {k: (bool(v) if isinstance(v, (bool, np.bool_)) else v) for k, v in chk.items()}
print(json.dumps(chk, ensure_ascii=False))
print('split', sp)
json.dump(chk, open(os.path.join(SD, 'selftest_full_checks.json'), 'w'), ensure_ascii=False)
