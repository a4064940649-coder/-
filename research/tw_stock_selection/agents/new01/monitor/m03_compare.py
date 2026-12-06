#!/usr/bin/env python3
"""MON-37：用自寫引擎 m02_engine（不 import cblib／run.py）重算 6 主格、比對 results.json 與 nav_main；PREREG 字面起點（2008-01-02 開盤起交易）下的選格與 K1～K5；
比較基準 30/70、定存、0050、CB 等權指數、與 SURGE 相關、50/50 合併。python3 -I -B m03_compare.py   輸出 stdout（tee -a m03_out.txt）、m03_summary.json"""
import sys, json, math
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/new01/monitor')
import numpy as np, pandas as pd
import m02_engine as E
RS = E.RS; N01 = RS / 'agents/new01'
R = json.load(open(N01 / 'results.json'))
nm = pd.read_csv(N01 / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
out = {}
W = E.W
# ---------------- 1. 6 主格 × 3 成本 對 results.json
mx = 0.0; rows = []
navs = {}; trs = {}
for name, (U, TP) in E.cells.items():
    for cost, cm in (('strict', 1.0), ('x2', 2.0), ('zero', 0.0)):
        nav, tr, inv = E.run(U, TP, cost=cm)
        navs[(name, cost)] = nav; trs[(name, cost)] = tr
        for w in W:
            mine = E.stats(nav, *W[w]); th = R['cells'][name][cost][w]
            d1 = abs(mine['CAGR'] - th['CAGR']) * 100; d2 = abs(mine['MDD'] - th['maxDD']) * 100; d3 = abs(mine['Sharpe'] - th['sharpe'])
            mx = max(mx, d1, d2)
            nt_m = E.tstats(tr, *W[w])['n']; nt_t = R['cells'][name][cost]['trades'][w].get('n')
            rows.append((name, cost, w, round(mine['CAGR'] * 100, 4), round(th['CAGR'] * 100, 4), round(d1, 6), round(d2, 6), round(d3, 6), nt_m, nt_t))
df = pd.DataFrame(rows, columns=['cell', 'cost', 'win', 'CAGR_mine', 'CAGR_theirs', 'dCAGR_pp', 'dMDD_pp', 'dSharpe', 'ntr_mine', 'ntr_theirs'])
print(df.to_string(index=False))
print('6 格×3 成本×3 段 年化／MDD 最大差（pp）', mx, '；交易數不符列數', int((df.ntr_mine != df.ntr_theirs).sum()))
out['max_diff_pp_all_cells'] = mx
# 逐日淨值
for c in ('strict', 'x2', 'zero'):
    a = navs[('P101_TP120', c)]; b = nm[f'nav_{c}']
    x = pd.concat([a, b], axis=1).dropna()
    print(f'P101_TP120 {c} 逐日淨值 對 nav_main：{len(x)} 日，最大相對差 {float((x.iloc[:,0]/x.iloc[:,1]-1).abs().max()):.2e}，最大絕對差 {float((x.iloc[:,0]-x.iloc[:,1]).abs().max()):.4f} 元')
# 交易逐筆比對
tm = pd.read_csv(N01 / 'trades_main.csv.gz')
mine = trs[('P101_TP120', 'strict')].copy()
mine['k'] = mine['code'] + '|' + mine['ent_date'].dt.strftime('%Y-%m-%d'); tm['k'] = tm['code'].str.split('#').str[0] + '|' + tm['ent_date']
mg = tm.merge(mine, on='k', suffixes=('_t', '_m'))
print('交易筆數 他', len(tm), '我', len(mine), '對上', len(mg), '；出場日不同', int((mg['exit_date_t'] != mg['exit_date_m'].dt.strftime('%Y-%m-%d')).sum()),
      '；單位不同', int((mg['units'] != mg['q0']).sum()), '；損益最大差（元）', float((mg['pnl_t'] - mg['pnl_m']).abs().max()))
# ---------------- 2. 比較基準等（自寫）
CAL = E.CAL
e = pd.read_csv(RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
E50 = e.reindex(CAL.union(e.index)).ffill().reindex(CAL).to_numpy()
def bench(start='2007-12-28', w=0.3, lag=0):
    rate = E.RATE if lag == 0 else E.daily_rate(lag)
    t0 = int(np.searchsorted(CAL.values, np.datetime64(start)))
    v = np.full(len(CAL), np.nan); v[t0] = 1e7; a = 1e7 * w; b = 1e7 * (1 - w)
    for t in range(t0 + 1, len(CAL)):
        a *= E50[t] / E50[t - 1]; b *= 1 + rate[t]; v[t] = a + b
        if CAL[t].month != CAL[t - 1].month:
            a, b = v[t] * w, v[t] * (1 - w)
    return pd.Series(v[t0:], index=CAL[t0:])
B = bench()
x = pd.concat([B, nm['bench_30_70']], axis=1).dropna()
print('基準 30/70 自算 對 nav_main 最大相對差', float((x.iloc[:, 0] / x.iloc[:, 1] - 1).abs().max()))
for w in W:
    s = E.stats(B, *W[w]); th = R['bench']['mix30_70'][w]
    print(f'  基準 {w}: 我 {s["CAGR"]*100:.4f}% MDD {s["MDD"]*100:.3f}% ｜ 他 {th["CAGR"]*100:.4f}% MDD {th["maxDD"]*100:.3f}%')
BL = bench(lag=2)
print('  基準（利率延後 2 月）驗證', round(E.stats(BL, *W['valid'])['CAGR'] * 100, 4), '訓練', round(E.stats(BL, *W['train'])['CAGR'] * 100, 4))
# 0050 與定存
t0 = int(np.searchsorted(CAL.values, np.datetime64('2007-12-28')))
e50n = pd.Series(1e7 * E50[t0:] / E50[t0], index=CAL[t0:]); cashn = pd.Series(1e7 * np.r_[1, np.cumprod(1 + E.RATE[t0 + 1:])], index=CAL[t0:])
for lab, s, k in (('0050', e50n, 'e50'), ('定存', cashn, 'cash')):
    print(f'  {lab}: ' + '；'.join(f'{w} 我 {E.stats(s, *W[w])["CAGR"]*100:.3f}% 他 {R["bench"][k][w]["CAGR"]*100:.3f}%' for w in W))
# CB 等權指數與變體
C, TRD = E.C, E.TRD
P = pd.DataFrame(np.where(TRD, C, np.nan)).ffill().to_numpy()
alive = (np.arange(len(CAL))[:, None] >= E.FIRST[None, :]) & (np.arange(len(CAL))[:, None] <= E.LASTR[None, :])
P = np.where(alive, P, np.nan)
with np.errstate(invalid='ignore', divide='ignore'):
    rr = P[1:] / P[:-1] - 1
def ew(rmat, lab):
    ok = np.isfinite(rmat); m = np.where(ok.sum(1) > 0, np.nansum(np.where(ok, rmat, 0), 1) / np.maximum(ok.sum(1), 1), 0)
    m = np.r_[0.0, m]; s = pd.Series(1e7 * np.cumprod(1 + m[t0:]) / (1 + m[t0]), index=CAL[t0:])
    print(f'  CB 等權 {lab}: ' + '；'.join(f'{w} {E.stats(s, *W[w])["CAGR"]*100:.2f}% Sh {E.stats(s, *W[w])["Sharpe"]:.2f}' for w in W))
    return s
cbew = ew(rr, '研究員定義（每日等權、估值價）')
print('    他 results：', {w: round(R['bench']['cb_ew_index'][w]['CAGR'] * 100, 2) for w in W})
Pm = P[:-1]
ew(np.where(Pm <= 105, rr, np.nan), '只含前一日估值 ≤105 的債')
ew(np.where((Pm >= 95) & (Pm <= 101), rr, np.nan), '只含前一日估值 95～101 的債')
ew(np.where(Pm > 130, rr, np.nan), '只含前一日估值 >130 的債')
ew(np.clip(rr, -0.1, 0.1), '日報酬截在 ±10%')
# 每日報酬分位
fin = rr[np.isfinite(rr)]
print('    估值價日報酬：筆數', fin.size, '>+10% 筆數', int((fin > 0.1).sum()), '<−10% 筆數', int((fin < -0.1).sum()), '最大', float(fin.max()), '最小', float(fin.min()))
# 市值不可得，改用月等權（每月初等權買入、持有到月底）
mon = CAL.to_period('M')
mret = []
for pm in pd.unique(mon[t0 + 1:]):
    idx = np.flatnonzero(mon == pm); a0 = idx[0] - 1; a1 = idx[-1]
    pa, pb = P[a0], P[a1]
    # 月中下櫃者用最後估值（P 在下櫃後 NaN → 取月內最後有值）
    blk = P[a0:a1 + 1]; lastv = pd.DataFrame(blk).ffill().to_numpy()[-1]
    ok = np.isfinite(pa) & np.isfinite(lastv)
    mret.append(float(np.mean(lastv[ok] / pa[ok] - 1)) if ok.any() else 0.0)
mser = pd.Series(np.cumprod(1 + np.array(mret)), index=pd.unique(mon[t0 + 1:]))
yrs = len(mret) / 12
print(f'  CB 等權（月初等權、月內持有）全期年化（日曆）{(mser.iloc[-1]) ** (1 / yrs) - 1:.4%}')
# ---------------- 3. 相關與 50/50
sg = pd.read_csv(RS / 'agents/long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC'].reindex(CAL)
sel = navs[('P101_TP120', 'strict')]
def corr(a, b, w):
    ra, rb = a.pct_change(), b.reindex(a.index).pct_change()
    m = (ra.index >= pd.Timestamp(W[w][0] + '-01')) & (ra.index <= pd.Period(W[w][1], 'M').to_timestamp(how='end'))
    z = pd.concat([ra[m], rb[m]], axis=1).dropna(); return round(float(z.corr().iloc[0, 1]), 4)
print('相關 選中格 vs SURGE', {w: corr(sel, sg, w) for w in W}, '他', R['cells']['P101_TP120']['corr']['surge'])
print('相關 選中格 vs 0050', {w: corr(sel, e50n, w) for w in W}, '他', R['cells']['P101_TP120']['corr']['e50'])
print('相關 0050 vs SURGE', {w: corr(e50n, sg, w) for w in W}, '他', R['corr_e50_surge'])
ra, rb = sel.pct_change(), sg.reindex(sel.index).pct_change()
z = pd.concat([ra, rb], axis=1).dropna()
cmb = pd.concat([pd.Series([1.0], index=[z.index[0] - pd.Timedelta(days=1)]), (1 + 0.5 * z.iloc[:, 0] + 0.5 * z.iloc[:, 1]).cumprod()])
for w in ('valid', 'full'):
    s = E.stats(cmb, *W[w]); th = R['combo_surge_5050'][w]
    print(f'50/50 {w}: 我 {s["CAGR"]*100:.2f}% MDD {s["MDD"]*100:.2f}% Sh {s["Sharpe"]:.2f} ｜ 他 {th["CAGR"]*100:.2f}% MDD {th["maxDD"]*100:.2f}% Sh {th["sharpe"]:.2f}')
    s2 = E.stats(sg.dropna(), *W[w]); print(f'   SURGE 單獨 {w}: {s2["CAGR"]*100:.2f}% MDD {s2["MDD"]*100:.2f}% Sh {s2["Sharpe"]:.2f}')
print('  註：合併序列第一個點日期＝', z.index[0].date(), '（SURGE 2008-01-02 起；50/50 從 2008-01-03 報酬起算）')
# ---------------- 4. PREREG 字面起點（2007-12-31 收盤＝本金、2008-01-02 開盤起交易）
print('\n=== 起點改為 PREREG 字面（2008-01-02 起交易）：6 主格嚴成本／×2')
B2 = bench(start='2007-12-31')
alt = {}
for name, (U, TP) in E.cells.items():
    n1, t1, _ = E.run(U, TP, start='2007-12-31'); n2, t2, _ = E.run(U, TP, cost=2.0, start='2007-12-31')
    alt[name] = dict(train=E.stats(n1, *W['train']), valid=E.stats(n1, *W['valid']), ntr_train=E.tstats(t1, *W['train'])['n'],
                     valid_x2=E.stats(n2, *W['valid']), k5=E.tstats(t1, *W['valid']))
    a = alt[name]
    print(f"{name:11s} 訓練 {a['train']['CAGR']*100:5.2f}% Sh {a['train']['Sharpe']:.3f} 交易 {a['ntr_train']} | 驗證 {a['valid']['CAGR']*100:5.2f}% MDD {a['valid']['MDD']*100:.2f}% ×2 {a['valid_x2']['CAGR']*100:.2f}% 前10占 {a['k5']['top10_share']:.3f}")
el = [n for n in alt if alt[n]['ntr_train'] >= 60]
s_alt = sorted(el, key=lambda n: (-alt[n]['train']['Sharpe'], -alt[n]['train']['CAGR']))[0]
bv = E.stats(B2, *W['valid'])
print('選格（PREREG 字面起點）：', s_alt, '；基準驗證', round(bv['CAGR'] * 100, 3), 'MDD', round(bv['MDD'] * 100, 3))
a = alt[s_alt]
print('  K1', a['valid']['CAGR'] > bv['CAGR'], 'K2', a['valid_x2']['CAGR'] > bv['CAGR'], 'K3', a['valid']['MDD'] >= bv['MDD'] - 0.05, 'K5', a['k5']['top10_share'] <= 0.5)
out['alt_start'] = dict(selected=s_alt, cells={k: dict(train_cagr=v['train']['CAGR'], train_sh=v['train']['Sharpe'], valid_cagr=v['valid']['CAGR']) for k, v in alt.items()})
json.dump(out, open(E.OUT / 'm03_summary.json', 'w'), ensure_ascii=False, indent=1, default=str)
