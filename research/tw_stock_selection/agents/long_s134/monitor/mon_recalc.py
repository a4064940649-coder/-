#!/usr/bin/env python3
"""MON-02 監控員獨立重算（不 import longs134lib／s134lib／longlib）。一律 python3 -I -B。
期交所原始數值只在本機記憶體使用，輸出只寫訊號真假、日期與比對差異，不寫任何 PCR 數值。"""
import json, math, glob, hashlib, sys
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
TOP = HERE.parent                      # agents/long_s134
AG = TOP.parent
TW = AG.parent
ANN = 245
OUT = {}

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

# ---------- 基底
def load(name):
    b = pd.read_csv(AG / 'long_base_v3' / name, parse_dates=['date']).set_index('date')
    b['exec_day'] = b['exec_day'].astype(str).str.lower().isin(['true', '1', '1.0'])
    return b
b3 = load('base_daily_v3.csv.gz'); b3x2 = load('base_daily_v3_x2.csv.gz')
OUT['base_sha_v3'] = sha(AG / 'long_base_v3/base_daily_v3.csv.gz')
OUT['base_sha_v3_x2'] = sha(AG / 'long_base_v3/base_daily_v3_x2.csv.gz')
fz = pd.read_csv(TOP / 'nav_frozen.csv.gz', parse_dates=['date']).set_index('date')
OUT['base_col_vs_navC_maxabs'] = float((fz['base_v3_strict'] - b3['navC']).abs().max())
OUT['base_x2_col_vs_navC_maxabs'] = float((fz['base_v3_x2'] - b3x2['navC']).abs().max())
OUT['e0050_vs_e50C_maxrel'] = float((fz['e0050'] / (b3['e50C'] / b3['e50C'].iloc[0] * 1e6) - 1).abs().max())

# ---------- PCR 訊號：從期交所 raw/pcr 逐月原檔自己組（不用 tables/daily_summary）
rows = []
for f in sorted(glob.glob(str(TW / 'raw/ext_taifex/raw/pcr/*.csv.gz'))):
    d = pd.read_csv(f, encoding='cp950', index_col=False)
    rows.append(pd.DataFrame({'date': pd.to_datetime(d.iloc[:, 0].astype(str).str.strip(), format='%Y/%m/%d'),
                              'put_oi': d.iloc[:, 4].astype(float), 'call_oi': d.iloc[:, 5].astype(float),
                              'pcr': d.iloc[:, 6].astype(float)}))
p = pd.concat(rows).drop_duplicates('date').set_index('date').sort_index()
x = p['pcr'].dropna()
OUT['pcr_rows'] = int(len(x)); OUT['pcr_first'] = str(x.index[0].date())
OUT['pcr_ratio_col_vs_recomputed_maxabs'] = float((p['pcr'] - p['put_oi'] / p['call_oi'] * 100).abs().max())
# 和 daily_summary 的 pcr_oi_pct 是否同一份（只報差）
ds = pd.read_csv(TW / 'raw/ext_taifex/tables/daily_summary.csv.gz', parse_dates=['date'], usecols=['date', 'pcr_oi_pct']).set_index('date')['pcr_oi_pct'].dropna()
jj = x.index.intersection(ds.index)
OUT['raw_vs_daily_summary'] = dict(common=int(len(jj)), only_raw=int(len(x.index.difference(ds.index))), only_ds=int(len(ds.index.difference(x.index))),
                                   maxabs=float((x.loc[jj] - ds.loc[jj]).abs().max()))
# 自己寫 250 筆滾動 20 分位（線性內插，含當日），只用過去資料
v = x.values; n = len(v); thr = np.full(n, np.nan)
for i in range(249, n):
    w = np.sort(v[i - 249:i + 1]); h = (250 - 1) * 0.20; lo = int(math.floor(h)); thr[i] = w[lo] + (h - lo) * (w[lo + 1] - w[lo])
flag_d = pd.Series(np.where(np.isnan(thr), np.nan, (v < thr).astype(float)), index=x.index)
# t 日開盤只能用資料日 d < t 的最後一筆
tw = b3.index
pos = np.searchsorted(flag_d.index.values, tw.values, side='left') - 1
risk = pd.Series(flag_d.values[pos], index=tw)
used_date = pd.Series(flag_d.index.values[pos], index=tw)
OUT['lookahead_used_date_lt_t_all'] = bool((used_date.values < tw.values).all())
OUT['used_date_is_prev_tw_day_frac'] = float((used_date.values[1:] == tw.values[:-1]).mean())
cmp = (risk.fillna(0) > 0.5).astype(int) - fz['risk_PCR_q20'].fillna(0).astype(int)
OUT['risk_mismatch_days_all'] = int((cmp != 0).sum())
ex = b3.index[b3['exec_day'].values]
OUT['risk_mismatch_exec_days'] = int((cmp.loc[ex] != 0).sum()); OUT['n_exec_days'] = int(len(ex))
# 抽 5 個換股日（只報真假與所用資料日）
picks = []
for y in ['2008-07', '2011-08', '2015-08', '2018-06', '2022-03']:
    t = [d for d in ex if str(d)[:7] >= y][0]
    picks.append(dict(exec_day=str(t.date()), data_date_used=str(pd.Timestamp(used_date.loc[t]).date()),
                      window_first=str(x.index[x.index.get_loc(pd.Timestamp(used_date.loc[t])) - 249].date()),
                      my_risk=int(risk.loc[t] > 0.5), file_risk=int(fz.loc[t, 'risk_PCR_q20'])))
OUT['sample_exec_days'] = picks
# 用「未來資料」的錯誤版本若和檔案一樣就表示有前視（對照）
risk_bad = pd.Series(flag_d.reindex(tw).values, index=tw)   # 用當日 d=t
OUT['control_same_day_version_mismatch'] = int(((risk_bad.fillna(0) > 0.5).astype(int) != fz['risk_PCR_q20'].fillna(0).astype(int)).sum())

# ---------- overlay 自寫
CUT = b3.index[(b3['e50O'] != b3['e50C']).values][0]
OUT['cut'] = str(CUT.date())
FEE = 0.001425 * 0.28
CS, CB, EB, ES = FEE + 0.003 + 0.003 + 0.001, FEE + 0.003 + 0.001, FEE + 0.0005, FEE + 0.001 + 0.0005
def run(b, rk, disc=0.0, cm=1.0, open_all=False):
    idx = b.index; nC, nO, sf = b['navC'].values, b['navO'].values, b['stockfrac'].values
    eC, eO, exd = b['e50C'].values, b['e50O'].values, b['exec_day'].values
    r = rk.reindex(idx).fillna(0).values > 0.5
    i0 = 1                               # 2008-01-03
    X, Y = 1.0, 0.0; nav = np.full(len(idx), np.nan); nav[0] = 1e6; cur = 1.0; csum = 0.0; nsw = 0
    for t in range(i0, len(idx)):
        closefill = (idx[t] < CUT) and not open_all
        if closefill:
            X *= nC[t] / nC[t-1]; Y *= eC[t] / eC[t-1]
        else:
            X *= nO[t] / nC[t-1]; Y *= eO[t] / eC[t-1]
        if exd[t] or t == i0:
            tg = disc if r[t] else 1.0; tot = X + Y; dX = tg * tot - X
            s = sf[t] if closefill else sf[t-1]
            if abs(dX) > 1e-12:
                c = abs(dX) * (s if np.isfinite(s) else 0) * ((CS + EB) if dX < 0 else (ES + CB)) * cm
                if tg != cur: nsw += 1
                X += dX; Y -= dX; X *= 1 - c / tot; Y *= 1 - c / tot; csum += c / tot
            cur = tg
        if not closefill:
            X *= nC[t] / nO[t]; Y *= eC[t] / eO[t]
        nav[t] = (X + Y) * 1e6
    return pd.Series(nav, index=idx), nsw, csum

def win(nav, a, b):
    idx = nav.index; pa = pd.Period(a, 'M').to_timestamp(); pb = pd.Period(b, 'M').to_timestamp(how='end')
    w = idx[(idx >= pa) & (idx <= pb)]; pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    s = nav.loc[d0:w[-1]]; r = s.pct_change().iloc[1:]
    cagr = float((1 + r).prod() ** (ANN / len(r)) - 1); mdd = float((s / s.cummax() - 1).min())
    sd = r.std(ddof=1); sh = float(r.mean() / sd * math.sqrt(ANN))
    return dict(CAGR=cagr * 100, MDD=mdd * 100, calmar=cagr / abs(mdd), sharpe=sh, n=len(r), skew=float(r.skew()), kurt=float(r.kurt() + 3))
def dsr(sh, n, N, sk, ku, var=0.25):
    nd = NormalDist(); sr = sh / math.sqrt(ANN); vv = var / ANN; g = 0.5772156649
    em = math.sqrt(vv) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07~2025-04': ('2024-07-01', '2025-04-30')}
def bears(nav): return {k: round(float((nav.loc[a:b] / nav.loc[a:b].cummax() - 1).min()) * 100, 2) for k, (a, b) in BEARS.items()}
def yearly(nav):
    ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; o = {}
    for y, val in ye.items(): o[int(y)] = round(float(val / prev - 1) * 100, 2); prev = val
    return o
SEGS = {'全期': ('2008-01', '2026-10'), '2008-01~2015-06': ('2008-01', '2015-06'), '2015-07~2018-12': ('2015-07', '2018-12'),
        '訓練2008-01~2018-12': ('2008-01', '2018-12'), '驗證2019-01~2026-10': ('2019-01', '2026-10'), '2022-01~2026-10': ('2022-01', '2026-10')}

my, nsw, csum = run(b3, risk)
OUT['main_nswitch'] = nsw; OUT['main_costsum_pct'] = round(csum * 100, 2)
d = (my / fz['main_v3_strict'] - 1).abs()
OUT['main_vs_file_maxrel'] = float(d.max()); OUT['main_vs_file_last'] = [float(my.iloc[-1]), float(fz['main_v3_strict'].iloc[-1])]
base = b3['navC']; e50 = b3['e50C'] / b3['e50C'].iloc[0] * 1e6
res = {}
for nm, nav in [('frozen', my), ('base', base), ('e0050', e50)]:
    res[nm] = dict(seg={k: {kk: round(vv, 4) for kk, vv in win(nav, a, bb).items() if kk in ('CAGR', 'MDD', 'calmar', 'sharpe')} for k, (a, bb) in SEGS.items()},
                   bears=bears(nav), yearly=yearly(nav))
OUT['main'] = res
# 判定
f_tr, b_tr = win(my, '2008-01', '2018-12'), win(base, '2008-01', '2018-12')
f_va, b_va = win(my, '2019-01', '2026-10'), win(base, '2019-01', '2026-10')
dsr_f = dsr(f_va['sharpe'], f_va['n'], 4224, f_va['skew'], f_va['kurt']); dsr_b = dsr(b_va['sharpe'], b_va['n'], 4224, b_va['skew'], b_va['kurt'])
J = dict(T1=f_tr['MDD'] - b_tr['MDD'] >= 5, T2=f_tr['CAGR'] >= b_tr['CAGR'] - 3, T3=f_tr['calmar'] > b_tr['calmar'],
         J1=f_va['MDD'] - b_va['MDD'] >= 5, J2=f_va['CAGR'] >= b_va['CAGR'] - 3, J3=f_va['calmar'] > b_va['calmar'], J4=dsr_f > 0.95)
OUT['judge'] = {k: bool(v) for k, v in J.items()}; OUT['judge_all_pass'] = all(J.values())
OUT['dsr_valid'] = dict(frozen=round(dsr_f, 4), base=round(dsr_b, 4), frozen_var004=round(dsr(f_va['sharpe'], f_va['n'], 4224, f_va['skew'], f_va['kurt'], 0.04), 4))
# 成本×2、成本×0
x2, _, _ = run(b3x2, risk, cm=2.0); c0, _, _ = run(b3, risk, cm=0.0)
OUT['x2_vs_file_maxrel'] = float((x2 / fz['v3_x2'] - 1).abs().max()); OUT['cost0_vs_file_maxrel'] = float((c0 / fz['v3_cost0'] - 1).abs().max())
OUT['x2'] = {nm: {k: {kk: round(vv, 3) for kk, vv in win(nav, a, bb).items() if kk in ('CAGR', 'MDD', 'calmar')} for k, (a, bb) in SEGS.items() if k.startswith(('訓練', '驗證'))}
             for nm, nav in [('frozen', x2), ('base', b3x2['navC'])]}
# E2 開盤全期
e2, _, _ = run(b3, risk, open_all=True)
OUT['E2_vs_file_maxrel'] = float((e2 / fz['E2_orig_code_v3'] - 1).abs().max())
# D3：逐年拆解
yf, yb = res['frozen']['yearly'], res['base']['yearly']
def chain(ys, yr): return (np.prod([1 + yr[y] / 100 for y in ys])) ** (1 / len(ys))
tr_years = list(range(2008, 2019)); va_years = list(range(2019, 2026))
OUT['D3'] = dict(
    yearly_diff_pp={y: round(yf[y] - yb[y], 2) for y in yf},
    train_geo_excess_all_pp=round((chain(tr_years, yf) - chain(tr_years, yb)) * 100, 2),
    train_geo_excess_ex2018_pp=round((chain([y for y in tr_years if y != 2018], yf) - chain([y for y in tr_years if y != 2018], yb)) * 100, 2),
    valid_full_years_2019_2025_geo_excess_pp=round((chain(va_years, yf) - chain(va_years, yb)) * 100, 2),
    valid_ex2021_geo_excess_pp=round((chain([y for y in va_years if y != 2021], yf) - chain([y for y in va_years if y != 2021], yb)) * 100, 2),
    log_excess_sum_train=round(sum(math.log(1 + yf[y] / 100) - math.log(1 + yb[y] / 100) for y in tr_years), 4),
    log_excess_2018=round(math.log(1 + yf[2018] / 100) - math.log(1 + yb[2018] / 100), 4),
    log_excess_sum_valid_incl2026=round(sum(math.log(1 + yf[y] / 100) - math.log(1 + yb[y] / 100) for y in range(2019, 2027)), 4),
    log_excess_2021=round(math.log(1 + yf[2021] / 100) - math.log(1 + yb[2021] / 100), 4),
    log_excess_valid_ex2021=round(sum(math.log(1 + yf[y] / 100) - math.log(1 + yb[y] / 100) for y in range(2019, 2027) if y != 2021), 4))
json.dump(OUT, open(HERE / 'mon_recalc.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(OUT, ensure_ascii=False, indent=1))
