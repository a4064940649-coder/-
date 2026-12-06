#!/usr/bin/env python3
"""MON-44 補充檢查（不 import 研究員程式）。python3 -I -B mon44_extra.py
1 GAPUP__w 對齊（疑點 4）；2 各成分原淨值中 0050 貢獻比例；3 缺 2025-06-11～17 的影響；4 本體內 0050 進出成本拖累；
5 各成分自用 0050 欄與判定基準 e50 一致性；6 交易明細插值法（另一種方法）估閒置比例；7 W3 月中漂移與權重檢查。"""
import math
from pathlib import Path
import numpy as np
import pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents'); OUT = AG / 'data_monitor' / 'mon44'
ANN = 245


def rd(p):
    d = pd.read_csv(p); c0 = d.columns[0]; d[c0] = pd.to_datetime(d[c0]); return d.set_index(c0).sort_index()


def cagr(nav, a, b):
    nav = nav.dropna(); w = nav.index[(nav.index >= a) & (nav.index <= b)]; pre = nav.index[nav.index < w[0]]
    s = nav.loc[(pre[-1] if len(pre) else w[0]):w[-1]]; r = s.pct_change().iloc[1:]
    return float((1 + r).prod()) ** (ANN / len(r)) - 1, r


TR = (pd.Timestamp('2008-01-01'), pd.Timestamp('2019-03-31')); VA = (pd.Timestamp('2019-04-01'), pd.Timestamp('2026-10-31'))
FU = (pd.Timestamp('2008-01-01'), pd.Timestamp('2026-10-31'))

# ---------------- 1 GAPUP 對齊
g = rd(AG / 'new06' / 'nav_main.csv.gz')
rg = g['GAPUP'].pct_change(); re = g['E50'].pct_change(); rc = g['CASH'].pct_change()
w = g['GAPUP__w']
print('=== 1 GAPUP__w 對齊（new06/nav_main 本身日曆）')
for lag, lab in ((1, 'w(t−1)：收盤設定、隔日生效'), (0, 'w(t)：當日持有')):
    ww = w.shift(lag)
    pred = ww * re + (1 - ww) * rc
    e = (rg - pred).abs()
    sw = w.diff().abs() > 0
    print(f'  用 {lab}：|實際−預測| 中位 {e.median():.2e}、最大 {e.max():.4f}、>1e-6 天數 {(e > 1e-6).sum()}／{e.notna().sum()}；'
          f'非切換日最大 {e[~sw & ~sw.shift(1, fill_value=False)].max():.2e}')
sw_days = w.index[w.diff().abs() > 0]
print(f'  切換 {len(sw_days)} 次；例：{[str(d.date()) for d in sw_days[-4:]]}')
# MIX-01 的 W5 在日曆上用 g(t−1)；確認聯集日曆前值帶入時，切換日不落在 new06 缺日
ref = rd(AG / 'new09' / 'nav_main.csv.gz')
miss = ref.index.difference(g.index); miss = miss[(miss >= g.index[0])]
print(f'  new06 相對 new09 日曆缺日：{[str(d.date()) for d in miss]}；這些日子 GAPUP__w＝{w.reindex(w.index.union(miss)).ffill().reindex(miss).tolist()}')

# ---------------- 2 0050 貢獻比例
print('\n=== 2 原淨值中閒置 0050 的貢獻（f 取 MON-44 重建，與研究員 bodies 差 ≤5e-9）')
rb = pd.read_csv(OUT / 'recon_bodies_mon44.csv', parse_dates=['date']).set_index('date')
IDX = rb.index
comps = {'S1': ('swing01', 'E_M40', '0050'), 'S2': ('swing02', 'EI40X', '0050'), 'N3': ('new03', 'NDX_K5', '0050'),
         'N4': ('new04', 'FIRST_H20', 'e50'), 'N7': ('new07', 'MULTI_H120', 'e50'), 'N9': ('new09', 'sel_strict', 'e50')}
dep = ref['cash'].reindex(ref['cash'].index.union(IDX)).ffill().reindex(IDX); rdep = dep.pct_change()
rows = []
for k, (d, col, o50) in comps.items():
    x = rd(AG / d / 'nav_main.csv.gz')
    nav = x[col].dropna(); nav = nav.reindex(nav.index.union(IDX)).ffill().reindex(IDX)
    e = x[o50].reindex(x[o50].index.union(IDX)).ffill().reindex(IDX)
    r = nav.pct_change(); r50 = e.pct_change(); fl = rb[f'f_{k}'].shift(1)
    st = nav.first_valid_index()
    segs = {'valid': VA, 'train': (max(TR[0], st + pd.Timedelta(days=1)), TR[1]), 'full': (max(FU[0], st + pd.Timedelta(days=1)), FU[1])}
    for seg, (a, b) in segs.items():
        m = (IDX >= a) & (IDX <= b)
        c_orig, _ = cagr(nav, a, b)
        bd = (1 + (r - fl * (r50 - rdep)).where(IDX > st).fillna(0)).cumprod()     # 本體＋閒置定存
        bz = (1 + (r - fl * r50).where(IDX > st).fillna(0)).cumprod()               # 本體＋閒置現金 0 利息
        sl = (1 + (fl * r50).where(IDX > st).fillna(0)).cumprod()                   # 只算閒置 0050 這一塊（占總淨值）
        stk = (1 + (r - fl * r50).where(IDX > st).fillna(0)).cumprod()
        c_bd, _ = cagr(bd, a, b); c_bz, _ = cagr(bz, a, b); c_sl, _ = cagr(sl, a, b)
        rr = r[m]; ar_tot = rr.sum(); ar_50 = (fl * r50)[m].sum()
        lg_tot = np.log1p(rr).sum(); lg_50 = np.log1p((fl * r50)[m]).sum()
        rows.append(dict(comp=k, seg=seg, start=str(a.date()), orig_cagr=c_orig, body_dep_cagr=c_bd, body_cash0_cagr=c_bz, idle0050_sleeve_cagr=c_sl,
                         avg_idle_frac=float(fl[m].mean()), share_cagr_lost_if_dep=(c_orig - c_bd) / c_orig if c_orig else np.nan,
                         share_arith=ar_50 / ar_tot, share_log=lg_50 / lg_tot))
df = pd.DataFrame(rows); df.to_csv(OUT / 'share_0050.csv', index=False, float_format='%.6f')
for _, x in df.iterrows():
    print(f"  {x.comp} {x.seg:5s}（{x.start} 起）原 {x.orig_cagr*100:6.2f}% 本體＋定存 {x.body_dep_cagr*100:6.2f}% 本體＋現金0 {x.body_cash0_cagr*100:6.2f}% "
          f"| 平均閒置 {x.avg_idle_frac*100:5.1f}% 閒置0050那塊單獨 {x.idle0050_sleeve_cagr*100:6.2f}% | 0050 占比：年化差法 {x.share_cagr_lost_if_dep*100:6.1f}% "
          f"算術加總 {x.share_arith*100:6.1f}% 對數加總 {x.share_log*100:6.1f}%")
# 9 成分合計（W1 驗證段）：D3（原淨值）與 W1（本體）年化差
nm = rd(AG / 'mix01' / 'nav_mix.csv.gz')
for c in ('D3_unsplit_EW', 'W1_EW', 'W6_EW_IDLE_0050', 'e50'):
    print(f'  {c} 驗證 {cagr(nm[c], *VA)[0]*100:.2f}% 訓練 {cagr(nm[c], *TR)[0]*100:.2f}%')

# ---------------- 3 缺 2025-06-11～17
print('\n=== 3 2025-06-11～17 缺日')
gap = pd.DatetimeIndex(['2025-06-11', '2025-06-12', '2025-06-13', '2025-06-16', '2025-06-17'])
for d, col in (('swing01', 'E_M40'), ('swing02', 'EI40X'), ('new01', 'nav_strict'), ('new03', 'NDX_K5'), ('new04', 'FIRST_H20'), ('new05', 'sel_strict'),
               ('new06', 'GAPUP'), ('new07', 'MULTI_H120'), ('new09', 'sel_strict')):
    x = rd(AG / d / 'nav_main.csv.gz'); have = gap.isin(x.index).sum()
    eq = ''
    if have:
        v = x[col].reindex(gap); eq = f'；該 5 日淨值變動 {((v.iloc[-1] / x[col].loc[:"2025-06-10"].iloc[-1]) - 1) * 100:+.3f}%'
    print(f'  {d}：含缺日 {have}/5{eq}')
e = ref['e50'].loc['2025-06-09':'2025-06-19']; print('  new09 e50 2025-06-10～18：', e.round(0).tolist())
for c in ('W1_EW', 'W3_ERC', 'W5_EW_IDLE_GAPUP', 'e50'):
    s = nm[c]; s2 = s.drop(gap)
    a1, r1 = cagr(s, *VA); a2, r2 = cagr(s2, *VA)
    print(f'  {c} 驗證 年化 {a1*100:.3f}%（{len(r1)} 日）→ 去掉 5 日 {a2*100:.3f}%（{len(r2)} 日）；Sharpe {r1.mean()/r1.std()*math.sqrt(ANN):.4f}→{r2.mean()/r2.std()*math.sqrt(ANN):.4f}')

# ---------------- 4 本體內 0050 進出成本拖累（依研究員重建假設 0.09％買／0.19％賣）
print('\n=== 4 原題 0050 進出成本留在本體的拖累（估計，%／年，全期）')
sel = {'S1': ('swing01', 'E_M40'), 'S2': ('swing02', 'EI40X'), 'N3': ('new03', 'NDX_K5'), 'N4': ('new04', None), 'N7': ('new07', None), 'N9': ('new09', None)}
for k, (d, cell) in sel.items():
    t = pd.read_csv(AG / d / 'trades_main.csv.gz')
    if cell:
        t = t[t['cell'] == cell]
    x = rd(AG / d / 'nav_main.csv.gz'); col = comps[k][1]; nav = x[col].dropna()
    fl = pd.Series(0.0, nav.index)
    o = t.groupby('ent_date')['cost'].sum(); i = t.groupby('exit_date')['proceeds'].sum()
    net = i.reindex(i.index.union(o.index), fill_value=0) - o.reindex(i.index.union(o.index), fill_value=0)
    net.index = pd.to_datetime(net.index)
    c = np.where(net > 0, net * 0.0009, -net * 0.0019)
    navd = nav.reindex(net.index, method='ffill')
    drag = (pd.Series(c, net.index) / navd).sum() / ((nav.index[-1] - nav.index[0]).days / 365.25)
    gross = (pd.Series(np.abs(net.to_numpy()), net.index) / navd).sum() / ((nav.index[-1] - nav.index[0]).days / 365.25)
    print(f'  {k}：0050 年換手（|淨流量|/淨值）{gross:.2f} 倍、估計成本 {drag*100:.3f}%／年')

# ---------------- 5 各成分自用 0050 欄 vs 判定基準 e50
print('\n=== 5 成分自用 0050 欄 vs new09 e50（日報酬最大差、驗證年化）')
for d, o50 in (('swing01', '0050'), ('swing02', '0050'), ('new03', '0050'), ('new04', 'e50'), ('new05', 'e50'), ('new06', 'E50'), ('new07', 'e50'), ('new01', 'e50')):
    x = rd(AG / d / 'nav_main.csv.gz')[o50].dropna(); cmn = x.index.intersection(ref.index)
    dr = (x.loc[cmn].pct_change() - ref['e50'].loc[cmn].pct_change()).abs()
    print(f'  {d}.{o50}：共同日 {len(cmn)}、日報酬最大差 {dr.max():.2e}、驗證年化 {cagr(x, *VA)[0]*100:.3f}%（基準 {cagr(ref["e50"], *VA)[0]*100:.3f}%）')

# ---------------- 6 交易明細插值法估閒置比例（另一種方法）
print('\n=== 6 插值法（每筆持股市值由 cost 幾何插值到 proceeds）估平均股票部位 vs 4.1 式重建')
for k, (d, cell) in list(sel.items()) + [('N5', ('new05', None))]:
    t = pd.read_csv(AG / d / 'trades_main.csv.gz')
    if cell:
        t = t[t['cell'] == cell]
    col = comps[k][1] if k in comps else 'sel_strict'
    nav = rd(AG / d / 'nav_main.csv.gz')[col].dropna()
    ix = nav.index; T = len(ix); stock = np.zeros(T)
    e = ix.searchsorted(pd.to_datetime(t['ent_date'])); x_ = ix.searchsorted(pd.to_datetime(t['exit_date']))
    for a, b, co, pr in zip(e, x_, t['cost'].to_numpy(float), t['proceeds'].to_numpy(float)):
        if b <= a:
            continue
        n = b - a; gpos = (pr / co) if co > 0 and pr > 0 else 1.0
        stock[a:b] += co * gpos ** (np.arange(n) / n)
    fs = np.clip(stock / nav.to_numpy(), 0, 1)
    fr = 1 - rb[f'f_{k}'].reindex(ix)
    m = fr.notna().to_numpy()
    print(f'  {k}：插值法平均股票部位 {fs[m].mean()*100:.2f}% vs 4.1 式 {fr[m].mean()*100:.2f}%；逐日相關 {np.corrcoef(fs[m], fr[m])[0,1]:.3f}、平均絕對差 {np.abs(fs[m]-fr[m]).mean()*100:.2f} 點')
