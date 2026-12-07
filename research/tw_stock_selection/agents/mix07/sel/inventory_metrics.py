#!/usr/bin/env python3
"""MIX-07-SEL 盤點：只讀既有（MON 稽核過）樣本外淨值檔，計算 S1～S5、DSR（N=4,766）、年化波動與「同波動 0050」粗略對照。
不跑任何策略、不新增試驗。執行：python3 -I -B agents/mix07/sel/inventory_metrics.py
輸出：agents/mix07/sel/metrics_all.csv、agents/mix07/sel/yearly_selected.csv、agents/mix07/sel/s6_threshold.csv
口徑：
  年化（S1）＝日曆天 CAGR：(V_end/V_0)^(365.25/天數)−1，V_0＝窗口開始前最後一筆。另附 245 日口徑。
  MDD（S2）＝月底淨值（含起點）最大回撤；另附日收盤 MDD。
  逐年（S3）＝日曆年最後一筆／前一年最後一筆−1（2026 只到 10-22）。
  滾動 12 月（S4）＝月底淨值 12 個月報酬 >0 的比例。
  Sharpe（S5）＝(日報酬−rf_d) 平均÷標準差×√245；rf＝臺灣銀行 定存利率-一年期-機動（A13Rate，月值往後帶，2025-11 後沿用最後值），rf_d=(1+r)^(1/245)−1。
  DSR（S6）＝Bailey & López de Prado（longlib.dsr 同式，年化 Sharpe 變異 V=0.25、ANN=245），用超額日報酬、N=4,766。
  同波動 0050（BMV）＝每日 k·r50＋(1−k)·rf_d，k＝σ_strat／σ_0050（同窗口日報酬年化波動），k>1 代表以 rf 借款加槓桿；不扣成本、不扣融資利差；
    這只是粗略對照，不是 BENCH-01 的正式基準。
"""
import math
from pathlib import Path
from statistics import NormalDist
import numpy as np
import pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
AG = RS / 'agents'
OUT = AG / 'mix07/sel'
ANN = 245
N_TRIALS = 4766
SRV = 0.25
FULL = ('2008-01', '2026-10')

# ---------------------------------------------------------------- rf
a = pd.read_csv(RS / 'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz')
a = a[a['銀行'] == '臺灣銀行'][['年月', '定存利率-一年期-機動']].dropna()
per = pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in a['年月']])
RF_M = pd.Series(a['定存利率-一年期-機動'].to_numpy(float) / 100, index=per).sort_index()
RF_LAST = str(RF_M.index.max())


def rf_daily(idx):
    mp = pd.PeriodIndex(idx, freq='M')
    r = RF_M.reindex(RF_M.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy()
    return pd.Series((1 + r) ** (1 / ANN) - 1, index=idx)


def rd(p, **kw):
    return pd.read_csv(p, parse_dates=[0], index_col=0, **kw)


# 0050 含息（NEW-06R E50 欄，e50_spliced 市場日曆）作為唯一 0050 參考
E50 = rd(AG / 'new06r/nav_main.csv.gz', usecols=['date', 'E50'])['E50']


# ---------------------------------------------------------------- 指標
def dsr(r_ex, n_trials=N_TRIALS, V=SRV):
    r = r_ex.dropna(); n = len(r)
    sd = r.std(ddof=1)
    if n < 30 or sd == 0:
        return np.nan
    sr = r.mean() / sd; sk = float(r.skew()); ku = float(r.kurt()) + 3
    nd = NormalDist(); g = 0.5772156649; v = V / ANN
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return float(nd.cdf((sr - em) * math.sqrt(n - 1) / den))


def window(nav, a, b):
    nav = nav.dropna().astype(float)
    a0 = pd.Period(a, 'M').to_timestamp(); b1 = pd.Period(b, 'M').to_timestamp(how='end')
    pre = nav[nav.index < a0]
    w = nav[(nav.index >= a0) & (nav.index <= b1)]
    if len(w) < 30:
        return None
    if len(pre):
        w = pd.concat([pre.iloc[-1:], w])
    return w


def mdd(s):
    return float((s / s.cummax() - 1).min())


def metrics(nav, a, b, with_years=False):
    w = window(nav, a, b)
    if w is None:
        return None
    r = w.pct_change().iloc[1:]
    rf = rf_daily(r.index)
    ex = r - rf
    days = (w.index[-1] - w.index[0]).days
    g = w.iloc[-1] / w.iloc[0]
    me = w.resample('ME').last().dropna()
    me = pd.concat([w.iloc[:1], me[me.index > w.index[0]]]) if me.index[0] != w.index[0] else me
    roll = (me / me.shift(12) - 1).dropna()
    ye = w.groupby(w.index.year).last()
    yb = pd.concat([pd.Series([w.iloc[0]], index=[w.index[0].year - 1]), ye]).shift(1).loc[ye.index]
    yr = (ye / yb - 1)
    yr = yr[yr.index >= w.index[1].year]  # 去掉只含起點基準日的年份（例：2007-12-31）
    # 第一個日曆年若窗口不是從 1 月開始，只是部分年
    vol = float(r.std(ddof=1) * math.sqrt(ANN))
    # 同波動 0050
    e = E50.reindex(w.index).ffill()
    r50 = e.pct_change().iloc[1:]
    v50 = float(r50.std(ddof=1) * math.sqrt(ANN))
    k = vol / v50 if v50 > 0 else np.nan
    rb = k * r50 + (1 - k) * rf
    nb = (1 + rb).cumprod()
    nb = pd.concat([pd.Series([1.0], index=w.index[:1]), nb])
    nbm = nb.resample('ME').last()
    out = dict(start=str(w.index[1].date()), end=str(w.index[-1].date()),
               CAGR=g ** (365.25 / days) - 1, CAGR245=g ** (ANN / len(r)) - 1,
               MDD_me=mdd(me), MDD_d=mdd(w),
               loss_years=int((yr < 0).sum()), min_year=float(yr.min()), n_years=int(len(yr)),
               roll12_pos=float((roll > 0).mean()) if len(roll) else np.nan,
               sharpe_ex=float(ex.mean() / ex.std(ddof=1) * math.sqrt(ANN)),
               sharpe_raw=float(r.mean() / r.std(ddof=1) * math.sqrt(ANN)),
               vol=vol, DSR_4766=dsr(ex),
               k_0050=k, BMV_CAGR=float(nb.iloc[-1]) ** (365.25 / days) - 1,
               BMV_MDD_me=mdd(pd.concat([nb.iloc[:1], nbm[nbm.index > nb.index[0]]])),
               BMV_sharpe_ex=float((rb - rf).mean() / (rb - rf).std(ddof=1) * math.sqrt(ANN)))
    out['S1'] = out['CAGR'] >= 0.06
    out['S2'] = out['MDD_me'] >= -0.20
    out['S3'] = (out['loss_years'] <= 3) and (out['min_year'] >= -0.10)
    out['S4'] = out['roll12_pos'] >= 0.80
    out['S5'] = out['sharpe_ex'] >= 0.8
    out['S6'] = out['DSR_4766'] >= 0.95
    out['n_pass_S1_S5'] = int(sum(out[f'S{i}'] for i in range(1, 6)))
    if with_years:
        out['_years'] = yr
    return out


# ---------------------------------------------------------------- 來源清單
# (研究, 檔案, 欄, 標籤, 驗證窗口, 獨立於 SURGE, MON, 註記)
V19Q2 = ('2019-04', '2026-10'); V19M5 = ('2019-05', '2026-10'); V19 = ('2019-01', '2026-10'); V22 = ('2022-01', '2026-10')
SRC = []


def add(study, f, cols, valid, indep, mon, note, sel=()):
    for c in cols:
        SRC.append(dict(study=study, file=f, col=c, valid=valid, indep=indep, mon=mon,
                        note=note + ('；選中格' if c in sel else ''), selected=c in sel))


def cols_of(f):
    return list(pd.read_csv(AG / f, nrows=0).columns[1:])


f = 'new01/nav_main.csv.gz'
add('NEW-01', f, ['nav_strict', 'nav_x2', 'bench_30_70', 'cb_ew_index'], V19M5, True, 'MON-37',
    'ERRATA：起始日偏離 PREREG（字面應選 P101_TP130，仍不過）；cb_ew_index 不扣成本、不可交易；bench_30_70 不扣成本', sel=('nav_strict',))
for st, mon, nt in (('NEW-06', 'MON-41', 'ERRATA/MON-50：實際讀 EF17 月底數、PREREG 寫日平均（由 NEW-06R 修正）'),
                    ('NEW-06R', 'MON-52', '非盲重跑；選中 GAPUP K5 DSR 0.305；單月翻轉 12/22 破 K2/K4/K6')):
    f = f'{st.lower().replace("-", "")}/nav_main.csv.gz'
    cs = [c for c in cols_of(f) if not c.endswith('__w') and c != 'SURGE_navC']
    add(st, f, cs, V19Q2, True, mon, nt, sel=('GAPUP',))
f = 'mix01/nav_mix.csv.gz'
cs = [c for c in cols_of(f) if c not in ('D1_main_plus_SURGE',)]
add('MIX-01', f, cs, V19Q2, True, 'MON-44', '驗證段非乾淨樣本外（成分結果已公開）；ERRATA 9 項文字', sel=('W3_ERC',))
add('MIX-01', f, ['D1_main_plus_SURGE'], V19Q2, False, 'MON-44', '含 SURGE')
f = 'mix02/nav_main.csv.gz'
add('MIX-02', f, cols_of(f), V19Q2, True, 'MON-46', '143 格；回撤優勢主要來自被迫閒置現金（MON-46）', sel=('P_TMVG_L200_M52_N10Q',))
f = 'mix03/nav_main.csv.gz'
cs = [c for c in cols_of(f) if '__' not in c and c not in ('GAP_state', 'WF_stitched')]
add('MIX-03', f, cs + ['H_CASH__x2'], V19Q2, True, 'MON-47', '最終樣本外 2019-04 起', sel=('H_CASH',))
f = 'mix04/nav_main.csv.gz'
cs = [c for c in cols_of(f) if ('__' not in c or c == 'B4__x2') and c not in ('regime_prevclose', 'WF_stitched')]
add('MIX-04', f, cs, V19Q2, True, 'MON-48', 'MON-48 事後 12 變體已計入 N', sel=('B4',))
f = 'mix05/nav_hist.csv.gz'
cs = ['M3', 'M4', 'M3__x2', 'M4__x2']
add('MIX-05', f, cs, V19Q2, True, 'MON-51', '歷史非盲、只描述（看過 MIX-04 後挑出）；前推待 2028-12-31')
f = 'long_s30/nav_main.csv.gz'
add('LONG-S30', f, ['LOWB_basket_v3cost', 'LOWB_basket_x2cost'], V19, True, 'MON-13',
    'ERRATA：2013 前股本非 PIT（訓練段數字大改）；低β 30 檔籃本體（不含 SURGE）')
# MIX-01 成分本體（閒置改定存；mixlib.bodies）
bd = pd.read_csv(AG / 'mix01/bodies.csv.gz', parse_dates=[0], index_col=0)
BODY = {}
for c in [c for c in bd.columns if c.startswith('body|')]:
    r = bd[c]
    st = r.first_valid_index()
    nav = (1 + r.loc[st:].fillna(0)).cumprod()
    BODY[c] = nav
    SRC.append(dict(study='MIX-01 成分本體', file='mix01/bodies.csv.gz', col=c, valid=V19Q2, indep=True, mon='MON-44',
                    note=f'閒置改定存的本體日報酬（起 {st.date()}）；MON-44：0050 進出成本留在本體、重建費率高約 1.2 倍', selected=False))
# 含 SURGE 的參考（不符獨立要求，只列對照）
for st, f, cs, mon in (
        ('LONG-BASE', 'long_base_v3/base_daily_v3.csv.gz', ['navC'], 'MON-01'),
        ('LONG-TIMING', 'long_timing/nav_main.csv.gz', ['D_MA200B', 'M_MA200'], 'MON-24'),
        ('LONG-S54', 'long_s54/nav_main.csv.gz', ['MA120_CASH|v3_strict_B2', 'MA200_CASH|v3_strict_B2'], 'MON-09'),
        ('LONG-S8', 'long_s8/nav_main.csv.gz', ['C06|v3_strict', 'C05|v3_strict', 'C04|v3_strict', 'S60|v3_strict'], 'MON-12'),
        ('LONG-S38', 'long_s38/nav_main.csv.gz', [c for c in cols_of('long_s38/nav_main.csv.gz') if c.endswith('|v3_strict')], 'MON-14'),
        ('LONG-S137', 'long_s137/nav_long_s137.csv.gz', ['G3_BG30', 'C30_cash', 'G6_BG15'], 'MON-06'),
        ('LONG-S80', 'long_s80/nav_main.csv.gz', ['rule_v3s'], 'MON-23'),
        ('S139', 's139_hedge_2008_2026/nav_s139.csv.gz', ['C_cash'], 'MON-01'),
        ('LONG-S30', 'long_s30/nav_main.csv.gz', ['v3_strict|LOWB'], 'MON-13')):
    add(st, f, cs, V19, False, mon, '含 SURGE（不符獨立要求，只作對照）')
# 未經 MON 稽核：S120 驗證段日報酬
s120 = pd.read_csv(AG / 's120_cross_asset_etf/frozen_daily_returns_valid.csv', parse_dates=[0], index_col=0)['ret']
S120NAV = pd.concat([pd.Series([1.0], index=[s120.index[0] - pd.Timedelta(days=3)]), (1 + s120).cumprod()])
SRC.append(dict(study='S120', file='s120_cross_asset_etf/frozen_daily_returns_valid.csv', col='ret(B 固定 40/30/20/10)', valid=V22,
                indep=True, mon='未經 MON', note='未獨立重現；只有驗證段日報酬，沒有 2008～2021', selected=True))

# ---------------------------------------------------------------- 計算
CACHE = {}
rows, years = [], {}
for s in SRC:
    if s['study'] == 'S120':
        nav = S120NAV
    elif s['file'] == 'mix01/bodies.csv.gz':
        nav = BODY[s['col']]
    else:
        if s['file'] not in CACHE:
            CACHE[s['file']] = rd(AG / s['file'])
        nav = CACHE[s['file']][s['col']]
    for seg, (a, b) in (('full', FULL), ('valid', s['valid'])):
        if s['study'] == 'S120' and seg == 'full':
            continue
        m = metrics(nav, a, b, with_years=True)
        if m is None:
            continue
        yr = m.pop('_years')
        if seg == 'full':
            years[(s['study'], s['col'])] = yr
        rows.append({**{k: s[k] for k in ('study', 'col', 'indep', 'mon', 'selected', 'note', 'file')}, 'seg': seg,
                     'seg_def': f'{a}～{b}', **m})
M = pd.DataFrame(rows)
M.to_csv(OUT / 'metrics_all.csv', index=False, float_format='%.6f')

# 0050 本身
for seg, (a, b) in (('full', FULL), ('valid', V19Q2)):
    print('0050', seg, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in metrics(E50, a, b).items()})

# 逐年：選中格與重點格
KEY = [('NEW-01', 'nav_strict'), ('NEW-01', 'bench_30_70'), ('NEW-06R', 'GAPUP'), ('NEW-06R', 'GAPUP_H'), ('NEW-06', 'GAPUP'),
       ('NEW-06', 'GAPUP_H'), ('NEW-06R', 'D1_MA200'), ('NEW-06R', 'E50'), ('NEW-06R', 'CASH'), ('MIX-01', 'W3_ERC'), ('MIX-01', 'W2_INVVOL'),
       ('MIX-01', 'W4_MINVAR40'), ('MIX-01', 'W5_EW_IDLE_GAPUP'), ('MIX-03', 'H_CASH'), ('MIX-03', 'H_HALF'), ('MIX-04', 'B3'),
       ('MIX-02', 'P_TMVG_L200_M52_N10Q'), ('LONG-S30', 'LOWB_basket_v3cost'), ('LONG-TIMING', 'D_MA200B')]
Y = pd.DataFrame({f'{a}|{b}': years[(a, b)] for a, b in KEY if (a, b) in years})
Y.index.name = 'year'
Y.to_csv(OUT / 'yearly_selected.csv', float_format='%.4f')

# ---------------------------------------------------------------- S6 門檻
nd = NormalDist(); g = 0.5772156649
rows = []
for N in (1, 10, 100, 1000, 4766):
    em_ann = 0.0 if N <= 1 else math.sqrt(SRV) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    for yrs in (7.5, 18.8):
        n = int(round(yrs * ANN))
        # 常態（skew 0、kurt 3）下 DSR=0.95 所需年化 SR：SR_d ≥ em_d + 1.645·sqrt(1+SR_d²/2)/sqrt(n−1)（迭代）
        emd = em_ann / math.sqrt(ANN); s = emd
        for _ in range(50):
            s = emd + nd.inv_cdf(0.95) * math.sqrt(1 + s * s / 2) / math.sqrt(n - 1)
        rows.append(dict(N=N, years=yrs, n_obs=n, E_max_SR_ann=em_ann, SR_ann_needed=s * math.sqrt(ANN)))
for V in (0.10, 0.25):
    pass
S6 = pd.DataFrame(rows)
# 另列 V 敏感度（N=4766）
extra = []
for V in (0.05, 0.10, 0.25, 0.50):
    em_ann = math.sqrt(V) * ((1 - g) * nd.inv_cdf(1 - 1 / 4766) + g * nd.inv_cdf(1 - 1 / (4766 * math.e)))
    for yrs in (7.5, 18.8):
        n = int(round(yrs * ANN)); emd = em_ann / math.sqrt(ANN); s = emd
        for _ in range(50):
            s = emd + nd.inv_cdf(0.95) * math.sqrt(1 + s * s / 2) / math.sqrt(n - 1)
        extra.append(dict(N=4766, V=V, years=yrs, n_obs=n, E_max_SR_ann=em_ann, SR_ann_needed=s * math.sqrt(ANN)))
S6['V'] = SRV
S6 = pd.concat([S6, pd.DataFrame(extra)], ignore_index=True)
S6.to_csv(OUT / 's6_threshold.csv', index=False, float_format='%.4f')
print('rf last month', RF_LAST)
print(S6.to_string())
