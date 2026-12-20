#!/usr/bin/env python3
"""REGIME-ATTRIBUTION：SURGE 帳戶分環境損益拆解（純描述、試驗數 +0）。執行：python3 -I -B regime_attribution.py
只讀既有輸出，不重跑引擎、不測任何新規則、不算任何假設績效。只寫本資料夾 regime_attribution_results.json。

輸入（全部是既有檔）：
  agents/long_base_v3/base_daily_v3.csv.gz   正式 2008～2026 連續帳戶（V_BRIDGE v3）逐日 navC、stockfrac、e50C、e50O、exec_day
  agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv   0050 含息收盤（2003-07 起，供均線暖機）
  agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz   交易明細（只用來核對拆帳）
  benchmark/out/bench_daily.csv              既有基準示範序列 BVOL15／BVOL20（只取到 2026-10-22）
  xq_scripts/site/navs_official.csv.gz       正式引擎 2015-07 起（E0|W10_70；只做交叉核對）

環境定義（先寫死，見 REGIME_ATTRIBUTION.md 第一節；兩種都報，不挑）：
  P＝0050 含息收盤。t 日的環境只用 t−1 日（含）以前的 P。
  定義 A（200 日線＋斜率）：M＝P 的 200 日簡單均線。
      多頭：P[t−1] > M[t−1] 且 M[t−1] > M[t−21]；空頭：P[t−1] < M[t−1] 且 M[t−1] < M[t−21]；其餘＝盤整。
  定義 B（季線／年線排列）：M60、M240＝60、240 日簡單均線。
      多頭：P[t−1] > M60[t−1] > M240[t−1]；空頭：P[t−1] < M60[t−1] < M240[t−1]；其餘＝盤整。

拆帳公式（N＝navC，w＝stockfrac，r50＝e50C 日報酬，O／C＝e50O／e50C）：
  帳戶日損益 dN[t]＝N[t]−N[t−1]
  0050 部位損益 d50[t]：
     非換股日：(1−w[t−1])·N[t−1]·r50[t]
     換股日（開盤成交）：(1−w[t−1])·N[t−1]·(O[t]/C[t−1]−1) ＋ (1−w[t])·N[t]·(1−O[t]/C[t])
        （前半＝隔夜，用舊部位；後半＝盤中，用換股後收盤部位倒推開盤市值。2015-01-05 前 O＝C，後半為 0。）
  個股衛星損益 dS[t]＝dN[t]−d50[t]（餘額法：含個股價差與股息、全部交易成本含 0050 換手成本、極少量現金）
  貢獻（占前一日淨值）：c50＝d50/N[t−1]、cS＝dS/N[t−1]，c50＋cS＝帳戶日報酬 rA（恆等）
  選股超額 ex[t]＝rA[t]−r50[t]（＝衛星相對「同一筆錢放 0050」多賺的部分；非換股日恆等於 cS−w[t−1]·r50）
  各環境年化貢獻＝該環境各日貢獻的算術和 ÷ 天數 × 245（算術口徑，三項可加總）
  年化報酬（複利）＝Π(1+r)^(245/天數)−1；最大回撤＝只把該環境的日子接起來的回撤（不是真實帳戶回撤）
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parents[1]
ROOT = AG.parent
REPO = ROOT.parents[1]
ANN = 245
END = pd.Timestamp('2026-10-22')
PERIODS = {'全期_2008-2026': ('2008-01-01', '2026-10-31'), '前段_2008-2018': ('2008-01-01', '2018-12-31'), '後段_2019-2026': ('2019-01-01', '2026-10-31')}
REG = ['多頭', '盤整', '空頭']

base = pd.read_csv(AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')
e50 = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
e50 = e50.loc[:END]
assert base.index[-1] == END and len(base) == 4618
# 0050 序列一致性：基底 e50C 與銜接檔
chk_e50 = float((base['e50C'] / e50.reindex(base.index) - 1).abs().max())

# ---------------- 環境（只用 t−1 以前）
# 2008 以前用銜接檔暖機，2008 起用基底檔 e50C（同一序列；銜接檔缺 2025-06-11～06-17 五天 0050 分割停牌日，基底檔以前值補）
P = pd.concat([e50.loc[:base.index[0] - pd.Timedelta(days=1)], base['e50C']])
assert P.index.is_monotonic_increasing and P.index.is_unique
M200 = P.rolling(200).mean(); M60 = P.rolling(60).mean(); M240 = P.rolling(240).mean()
A = pd.Series('盤整', index=P.index)
A[(P > M200) & (M200 > M200.shift(20))] = '多頭'
A[(P < M200) & (M200 < M200.shift(20))] = '空頭'
A[M200.shift(20).isna()] = np.nan
Bd = pd.Series('盤整', index=P.index)
Bd[(P > M60) & (M60 > M240)] = '多頭'
Bd[(P < M60) & (M60 < M240)] = '空頭'
Bd[M240.isna()] = np.nan
regA = A.shift(1).reindex(base.index); regB = Bd.shift(1).reindex(base.index)   # t 日用 t−1 的狀態

# ---------------- 日報酬與拆帳
N = base['navC']; w = base['stockfrac']; C = base['e50C']; O = base['e50O']
rA = N.pct_change(); r50 = C.pct_change()
Np = N.shift(1); wp = w.shift(1).fillna(0.0)          # 2008-01-02 收盤全現金→01-03 才買 0050；首日 w 記 0
wc = w.fillna(0.0)
d50_plain = (1 - wp) * Np * r50
d50_exec = (1 - wp) * Np * (O / C.shift(1) - 1) + (1 - wc) * N * (1 - O / C)
d50 = d50_plain.where(~base['exec_day'], d50_exec)
dN = N.diff(); dS = dN - d50
D = pd.DataFrame({'rA': rA, 'r50': r50, 'c50': d50 / Np, 'cS': dS / Np, 'ex': rA - r50, 'w_prev': wp, 'dN': dN, 'd50': d50, 'dS': dS,
                  'regA': regA, 'regB': regB, 'exec': base['exec_day']}).iloc[1:]
# 帳戶首日（2008-01-03）：帳戶當天才買進 0050，報酬只有買進成本；0050 當日 −1.66% 不在帳戶內。照實保留。
D.loc[D.index[0], ['c50', 'd50']] = 0.0
D.loc[D.index[0], 'cS'] = D['rA'].iloc[0]; D.loc[D.index[0], 'dS'] = D['dN'].iloc[0]

bench = pd.read_csv(ROOT / 'benchmark/out/bench_daily.csv', parse_dates=['date']).set_index('date').loc[:END]
for k in ('BVOL15', 'BVOL20', 'B0050', 'rf'):
    D[k] = bench[k].reindex(D.index)
bench_missing = int(D[['BVOL15', 'BVOL20']].isna().sum().sum())
chk_b0050 = float((D['B0050'] - D['r50']).abs().iloc[5:].max())


def ann(r):
    r = np.asarray(r, float)
    return float(np.exp(np.log1p(r).sum() * ANN / len(r)) - 1) * 100 if len(r) else float('nan')


def mdd(r):
    v = np.concatenate([[1.0], np.cumprod(1 + np.asarray(r, float))])
    return float((v / np.maximum.accumulate(v) - 1).min()) * 100


def arith(x):
    return float(np.mean(x) * ANN * 100) if len(x) else float('nan')


def nw_t(x, q=10):
    """平均值的 Newey-West t（Bartlett 核、落後 10 日）；把該環境的日子接起來算，跨段接縫的自相關一併納入（粗略）。"""
    x = np.asarray(x, float); n = len(x)
    if n < 30:
        return float('nan')
    u = x - x.mean(); v = (u * u).sum() / n
    for k in range(1, q + 1):
        v += 2 * (1 - k / (q + 1)) * (u[k:] * u[:-k]).sum() / n
    return float(x.mean() / np.sqrt(v / n)) if v > 0 else float('nan')


def block(g, n_all):
    if len(g) == 0:
        return dict(n_days=0)
    o = dict(n_days=int(len(g)), share_days=len(g) / n_all * 100,
             cagr_surge=ann(g.rA), cagr_0050=ann(g.r50), cagr_bvol20=ann(g.BVOL20), cagr_bvol15=ann(g.BVOL15),
             excess_vs_0050_pp=ann(g.rA) - ann(g.r50), excess_vs_bvol20_pp=ann(g.rA) - ann(g.BVOL20), excess_vs_bvol15_pp=ann(g.rA) - ann(g.BVOL15),
             mdd_surge=mdd(g.rA), mdd_0050=mdd(g.r50), mdd_bvol20=mdd(g.BVOL20), mdd_bvol15=mdd(g.BVOL15),
             # 算術年化貢獻（百分點／年），三項可加
             arith_account=arith(g.rA), arith_0050=arith(g.r50), contrib_base0050=arith(g.c50), contrib_satellite=arith(g.cS),
             select_excess=arith(g.ex), select_excess_nw_t=nw_t(g.ex), satellite_nw_t=nw_t(g.cS), share0050_mean=float((1 - g.w_prev).mean() * 100), sat_as_0050=arith(g.w_prev * g.r50),
             # 個股占比
             w_mean=float(g.w_prev.mean() * 100), w_median=float(g.w_prev.median() * 100),
             # 衛星自有資金報酬率（年化算術；Σ衛星貢獻 ÷ Σ個股占比）
             sat_ret_on_capital=float(g.cS.sum() / g.w_prev.sum() * ANN * 100) if g.w_prev.sum() > 0 else float('nan'),
             # 金額（萬元）
             dN_wan=float(g.dN.sum() / 1e4), d50_wan=float(g.d50.sum() / 1e4), dS_wan=float(g.dS.sum() / 1e4),
             # 下跌日：帳戶虧損的來源（只取帳戶下跌日）
             loss_days=int((g.rA < 0).sum()),
             loss_from_base_share=float(g.c50[g.rA < 0].sum() / g.rA[g.rA < 0].sum() * 100),
             # 該環境帳戶報酬為負的月份片段：底倉占虧損比
             )
    return o


def episodes(reg, lab, min_len=20):
    """連續同一環境的段落（中間不容許其他環境）；回傳長度≥min_len 的段。"""
    x = (reg == lab).astype(int).values; idx = reg.index
    out = []; s = None
    for i, v in enumerate(x):
        if v and s is None:
            s = i
        if (not v or i == len(x) - 1) and s is not None:
            e = i if v else i - 1
            if e - s + 1 >= min_len:
                out.append((idx[s], idx[e], e - s + 1))
            s = None
    return out


OUT = dict(meta=dict(task='REGIME-ATTRIBUTION', trials_added=0, ann_days=ANN, end=str(END.date()), n_days=int(len(D)),
                     chk_e50_basefile_vs_spliced_max_rel=chk_e50, chk_B0050_vs_e50_max_abs_daily=chk_b0050, bench_missing=bench_missing,
                     unclassified_A=int(D.regA.isna().sum()), unclassified_B=int(D.regB.isna().sum())))
for dn, col in (('A_200日線與斜率', 'regA'), ('B_季線年線排列', 'regB')):
    OUT[dn] = {}
    for pn, (a, b) in PERIODS.items():
        g0 = D.loc[a:b]
        res = {lab: block(g0[g0[col] == lab], len(g0)) for lab in REG}
        res['合計'] = block(g0, len(g0))
        # 檢查：天數加總、貢獻加總
        res['_check'] = dict(days_sum=sum(res[l]['n_days'] for l in REG), days_total=len(g0),
                             contrib_identity_max_abs=float((g0.c50 + g0.cS - g0.rA).abs().max()),
                             dollars_sum_wan=sum(res[l]['dN_wan'] for l in REG), dollars_total_wan=float(g0.dN.sum() / 1e4),
                             weighted_arith=sum(res[l]['arith_account'] * res[l]['n_days'] for l in REG) / len(g0), arith_total=res['合計']['arith_account'])
        OUT[dn][pn] = res
    # 空頭段落清單
    eps = []
    for (s, e, n) in episodes(D[col], '空頭', 20):
        g = D.loc[s:e]
        eps.append(dict(start=str(s.date()), end=str(e.date()), n=int(n), ret_surge=float(((1 + g.rA).prod() - 1) * 100), ret_0050=float(((1 + g.r50).prod() - 1) * 100),
                        sum_c50=float(g.c50.sum() * 100), sum_cS=float(g.cS.sum() * 100), sum_ex=float(g.ex.sum() * 100), w_mean=float(g.w_prev.mean() * 100)))
    OUT[dn]['空頭段落_連續20日以上'] = eps
    OUT[dn]['空頭段落數_全部'] = len(episodes(D[col], '空頭', 1))
    OUT[dn]['環境切換次數'] = int((D[col] != D[col].shift(1)).sum() - 1)

# 多頭日 對 非多頭日：日選股超額平均差（年化百分點）與 Welch t（描述用；未校正自相關與多重比較）
dif = {}
for dn, col in (('A_200日線與斜率', 'regA'), ('B_季線年線排列', 'regB')):
    dif[dn] = {}
    for pn, (a, b) in PERIODS.items():
        g0 = D.loc[a:b]; x = g0.ex[g0[col] == '多頭']; y = g0.ex[g0[col] != '多頭']
        se = np.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))
        dif[dn][pn] = dict(bull=arith(x), nonbull=arith(y), diff=arith(x) - arith(y), welch_t=float((x.mean() - y.mean()) / se), n_bull=int(len(x)), n_nonbull=int(len(y)),
                           acct_nonbull_cagr=ann(g0.rA[g0[col] != '多頭']), e50_nonbull_cagr=ann(g0.r50[g0[col] != '多頭']))
OUT['bull_vs_nonbull_select_excess'] = dif
# 兩定義交叉表
OUT['cross_AB_days'] = pd.crosstab(D.regA, D.regB).reindex(index=REG, columns=REG).to_dict()

# 七段已知空頭（區間＝longlib.BEARS，同 s75 FINDINGS；段內 0050 的前高→谷底，事後標示，只作對照，不是環境定義）
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
KNOWN = {}
for k, (a, b) in BEARS.items():
    c = base['e50C'].loc[a:b]; dd = c / c.cummax() - 1; tr_ = dd.idxmin(); pk_ = c.loc[:tr_].idxmax()
    KNOWN[k] = (str(c.index[c.index.get_loc(pk_) + 1].date()), str(tr_.date()))     # 前高次日～谷底
kn = {}
for k, (a, b) in KNOWN.items():
    g = D.loc[a:b]
    kn[k] = dict(start=a, end=b, n=int(len(g)), ret_surge=float(((1 + g.rA).prod() - 1) * 100), ret_0050=float(((1 + g.r50).prod() - 1) * 100),
                 sum_rA=float(g.rA.sum() * 100), sum_c50=float(g.c50.sum() * 100), sum_cS=float(g.cS.sum() * 100), sum_ex=float(g.ex.sum() * 100), w_mean=float(g.w_prev.mean() * 100),
                 base_share_of_loss=float(g.c50.sum() / g.rA.sum() * 100),
                 shareA={l: float((g.regA == l).mean() * 100) for l in REG})
OUT['known_bear_windows_posthoc_label'] = kn

# 個股占比：逐年
OUT['w_by_year'] = {int(y): float(g.w_prev.mean() * 100) for y, g in D.groupby(D.index.year)}
# 個股占比：同一段期間內各環境（控制年代）
OUT['w_by_regime_and_era'] = {dn: {pn: {l: OUT[dn][pn][l].get('w_mean') for l in REG} for pn in PERIODS} for dn in ('A_200日線與斜率', 'B_季線年線排列')}

# ---------------- 核對
tr = pd.read_csv(AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz')
tb = tr[tr['version'] == 'V_BRIDGE'] if 'version' in tr.columns else tr
off = pd.read_csv(REPO / 'xq_scripts/site/navs_official.csv.gz', parse_dates=['date']).set_index('date')
o1 = off['E0|W10_70'].pct_change().dropna(); common = o1.index.intersection(D.index)
OUT['checks'] = dict(
    final_nav=float(N.iloc[-1]), dN_total_wan=float(D.dN.sum() / 1e4), d50_total_wan=float(D.d50.sum() / 1e4), dS_total_wan=float(D.dS.sum() / 1e4),
    trades_n=int(len(tb)), trades_pnl_sum_wan=float(tb['pnl'].sum() / 1e4),
    note='dS（餘額法）含 0050 換手成本約 22 萬與未實現損益；trades pnl 為逐筆已扣成本損益（含期末未平倉市值評價與否依引擎）。兩者應同量級。',
    official_E0_since_2015_07_corr_daily=float(np.corrcoef(o1.reindex(common), D.rA.reindex(common))[0, 1]),
    official_E0_cagr_2019on=ann(o1.loc['2019-01-01':]), cont_cagr_2019on=ann(D.rA.loc['2019-01-01':]),
    official_0050_vs_e50_max_abs=float((off['0050'].pct_change().reindex(common) - D.r50.reindex(common)).abs().max()),
    exec_days=int(D.exec.sum()), surge_train_vol_log=float(np.log1p(D.rA.loc[:'2018-12-31']).std(ddof=1) * np.sqrt(ANN) * 100),
    e0050_train_vol_log=float(np.log1p(D.r50.loc[:'2018-12-31']).std(ddof=1) * np.sqrt(ANN) * 100),
    max_rss_note='<0.3GB')
json.dump(OUT, open(HERE / 'regime_attribution_results.json', 'w'), ensure_ascii=False, indent=1, default=float)

# ---------------- 列印
def f(x, n=1):
    return 'nan' if x is None or not np.isfinite(x) else f'{x:.{n}f}'
print(json.dumps(OUT['meta'], ensure_ascii=False)); print(json.dumps(OUT['checks'], ensure_ascii=False))
for dn in ('A_200日線與斜率', 'B_季線年線排列'):
    for pn in PERIODS:
        print(f'\n== {dn} | {pn}'); R = OUT[dn][pn]; print('   check', {k: round(v, 4) for k, v in R['_check'].items()})
        print('環境  天數 占比 | 年化: SURGE 0050 BV20 BV15 | 超額: 0050 BV20 BV15 | MDD: SURGE 0050 BV20 | 算術: 帳戶 = 底倉 + 衛星 ; 0050全額 選股超額 | w均 衛星自有報酬 | 萬元: 帳戶 0050 個股 | 下跌日底倉占比')
        for l in REG + ['合計']:
            b = R[l]
            if not b.get('n_days'):
                print(l, 0); continue
            print(l, b['n_days'], f(b['share_days']), '|', f(b['cagr_surge']), f(b['cagr_0050']), f(b['cagr_bvol20']), f(b['cagr_bvol15']), '|', f(b['excess_vs_0050_pp']), f(b['excess_vs_bvol20_pp']), f(b['excess_vs_bvol15_pp']),
                  '|', f(b['mdd_surge']), f(b['mdd_0050']), f(b['mdd_bvol20']), '|', f(b['arith_account']), '=', f(b['contrib_base0050']), '+', f(b['contrib_satellite']), ';', f(b['arith_0050']), f(b['select_excess']),
                  '|', f(b['w_mean']), f(b['sat_ret_on_capital']), '|', f(b['dN_wan'], 0), f(b['d50_wan'], 0), f(b['dS_wan'], 0), '|', f(b['loss_from_base_share']), '| t選股', f(b['select_excess_nw_t'], 2), 't衛星', f(b['satellite_nw_t'], 2))
    print('空頭段落(≥20日):', OUT[dn]['空頭段落數_全部'], '段(全部)；切換', OUT[dn]['環境切換次數'])
    for e in OUT[dn]['空頭段落_連續20日以上']:
        print('  ', e['start'], e['end'], e['n'], 'SURGE', f(e['ret_surge']), '0050', f(e['ret_0050']), '底倉', f(e['sum_c50']), '衛星', f(e['sum_cS']), '選股超額', f(e['sum_ex']), 'w', f(e['w_mean']))
print('bull vs nonbull', json.dumps(dif, ensure_ascii=False))
print('\ncross', OUT['cross_AB_days'])
print('known bears:')
for k, v in kn.items():
    print('  ', k, v['n'], 'SURGE', f(v['ret_surge']), '0050', f(v['ret_0050']), 'Σ帳戶', f(v['sum_rA']), '底倉', f(v['sum_c50']), '衛星', f(v['sum_cS']), '選股超額', f(v['sum_ex']), 'w', f(v['w_mean']), '底倉占虧損', f(v['base_share_of_loss']), {a: round(b) for a, b in v['shareA'].items()})
print('w_by_year', {k: round(v, 1) for k, v in OUT['w_by_year'].items()})
