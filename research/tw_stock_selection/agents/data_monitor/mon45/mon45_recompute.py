# MON-45 獨立重算 NEW-10 基準期關鍵數字（不 import 研究員任何程式；自寫資料層、指標、OLS＋Newey-West）。
# 只讀 <= 2026-12-04。執行：cd agents/data_monitor/mon45 && python3 -I -B mon45_recompute.py
import glob
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.stats import norm

R = '/home/user/-/research/tw_stock_selection/'
OUT = R + 'agents/data_monitor/mon45/'
MAXD = pd.Timestamp('2026-12-04')
BRK = pd.Timestamp('2026-12-07')
B0 = pd.Timestamp('2023-12-07')
NY = ZoneInfo('America/New_York')
log = {}

# ---------------- 資料層
tx = pd.read_csv(R + 'raw/ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz')
tx['date'] = pd.to_datetime(tx['date'])
assert tx['date'].max() <= MAXD
tx = tx[tx['date'] >= '2007-01-01'].sort_values('date').reset_index(drop=True)
cal = pd.DatetimeIndex(tx['date'])
log['cal_main_n'] = int(((cal >= B0) & (cal <= MAXD)).sum())

parts = []
for f in sorted(glob.glob(R + 'raw/tsd_extra/daily/*/*.parquet')):
    ym = f.split('/')[-1][:7]
    if ym < '2014-11':
        continue
    d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'amount'])
    parts.append(d[d['market'] == 'twse'].drop(columns='market'))
tsd = pd.concat(parts, ignore_index=True)
tsd['date'] = pd.to_datetime(tsd['date'])
log['tsd_max'] = str(tsd['date'].max().date())
assert tsd['date'].max() <= MAXD
aso = pd.read_csv(R + 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str},
                  usecols=['date', 'code', 'open', 'high', 'low', 'close', 'amount', 'xflag'])
aso['date'] = pd.to_datetime(aso['date'])
aso = aso[(aso['date'] >= '2007-10-01') & (aso['date'] < tsd['date'].min())]
tsd['xflag'] = 0
px = pd.concat([aso, tsd], ignore_index=True)

ex = pd.concat([pd.read_csv(f, dtype=str) for f in glob.glob(R + 'raw/twt49u/twse-exright/*/*.csv.gz')])
ev = [ex[['date', 'code', 'ref_price']]]
rd = pd.read_csv(R + 'raw/twse_reduce/twse_reduce_events.csv', dtype=str)
ev.append(rd[['date', 'code', 'ref_price']])
e5 = pd.read_csv(R + 'raw/e50_tr_official/etf_0050_events.csv', dtype=str)
e5 = e5[e5['kind'] == '分割'][['date', 'ref_price']].assign(code='0050')
ev.append(e5)
ev = pd.concat(ev)
ev['date'] = pd.to_datetime(ev['date'])
ev['evref'] = pd.to_numeric(ev['ref_price'], errors='coerce')
ev = ev.dropna(subset=['evref']).drop_duplicates(['date', 'code'], keep='last')[['date', 'code', 'evref']]
assert ev['date'].max() <= MAXD

# 每檔：流動性（前 20 列成交值平均，至少 15，不含當日）、前收、前一市場日是否有成交
px = px[(px['open'] > 0) & (px['high'] > 0) & (px['low'] > 0) & (px['close'] > 0)]
px = px.sort_values(['code', 'date']).reset_index(drop=True)
px['liq20'] = px.groupby('code')['amount'].transform(lambda v: v.rolling(20, min_periods=15).mean().shift())
px = px[px['date'].isin(cal)].copy()
kpos = pd.Series(np.arange(len(cal)), index=cal)
px['k'] = kpos.reindex(px['date']).values
gb = px.groupby('code')
px['pc'] = gb['close'].shift()
px['pk'] = gb['k'].shift()
px = px.merge(ev, on=['date', 'code'], how='left')
px['ref'] = px['evref'].where(px['evref'].notna(), px['pc'])
keep = (px['pk'] == px['k'] - 1) & ~((px['xflag'] == 1) & px['evref'].isna())
px = px[keep].copy()
px['g'] = np.log(px['open'] / px['ref'])
px['i'] = np.log(px['close'] / px['open'])
px['r'] = px['g'] + px['i']
px['rng'] = (px['high'] - px['low']) / px['ref']
lim = np.where(px['date'] < pd.Timestamp('2015-06-01'), 0.07, 0.10)
px['bad'] = (px['g'].abs() > np.log1p(lim + 0.005)) | (px['r'].abs() > np.log1p(lim + 0.005) + 0.001)
log['limit_drop'] = int(px['bad'].sum())
# 核對事件日前收 vs TWT49U 官方前收
exx = ex[['date', 'code', 'prev_close']].copy()
exx['date'] = pd.to_datetime(exx['date'])
exx['opc'] = pd.to_numeric(exx['prev_close'], errors='coerce')
c = px[px['evref'].notna()].merge(exx[['date', 'code', 'opc']], on=['date', 'code'])
log['event_prevclose_check'] = [int((np.abs(c['pc'] / c['opc'] - 1) > 0.002).sum()), int(len(c))]
# 0050 分割日
log['0050_2025-06-18_in_sample'] = bool(((px['code'] == '0050') & (px['date'] == '2025-06-18')).any())


def is_dst(d):
    t = datetime(d.year, d.month, d.day, 1, 0, tzinfo=timezone.utc).astimezone(NY)
    return bool(t.dst() and t.dst().total_seconds() > 0)


def rvc(r):
    r = r.values
    n = len(r)
    out = np.full(n, np.nan)
    for t in range(n):
        w = np.concatenate([r[max(0, t - 10):t], r[t + 1:t + 11]])
        if len(w) >= 12:
            out[t] = np.log(np.sqrt(np.mean(w ** 2)))
    return out


def finish(s):
    s = s.sort_values('date').reset_index(drop=True).copy()
    s['share'] = s['g'] ** 2 / (s['g'] ** 2 + s['i'] ** 2)
    s['absg'] = s['g'].abs()
    s['ln_rv20'] = np.log(np.sqrt((s['r'] ** 2).rolling(20, min_periods=15).mean().shift()))
    s['ln_rvc'] = np.nan
    for m in [s['date'] < BRK, s['date'] >= BRK]:
        if m.sum():
            s.loc[m, 'ln_rvc'] = rvc(s.loc[m, 'r'])
    s['ln_rng'] = np.log(s['rng'].where(s['rng'] > 0))
    s['summer'] = [is_dst(d) for d in s['date']]
    s['month'] = s['date'].dt.month
    return s


S = {}
t = tx.copy()
t = t[t['date'] >= '2007-06-01']
t['ref'] = t['close'].shift()
t['g'] = np.log(t['open'] / t['ref'])
t['i'] = np.log(t['close'] / t['open'])
t['r'] = t['g'] + t['i']
t['rng'] = (t['high'] - t['low']) / t['ref']
S['TAIEX'] = finish(t.dropna(subset=['g']))
for cd in ['2330', '0050']:
    S[cd] = finish(px[(px['code'] == cd) & ~px['bad']][['date', 'g', 'i', 'r', 'rng']])

# 產業組合
T = pd.read_csv(R + 'agents/o_lc_sector_rotation_pit/raw/industry_pit.csv', dtype=str)
T['start'] = pd.to_datetime(T['start'])
T['end'] = pd.to_datetime(T['end']).fillna(pd.Timestamp('2100-01-01'))
AI = {'半導體業', '電腦及週邊設備業', '電子零組件業'}
EL = AI | {'光電業', '通信網路業', '電子通路業', '資訊服務業', '其他電子業', '數位雲端'}
q = px[(px['date'] >= '2015-02-01') & px['code'].str.match(r'^[1-9]\d{3}$') & ~px['bad']]
q = q[(q['liq20'] >= 5e7) & (q['pc'] >= 10)]
q = q.merge(T, on='code')
q = q[(q['date'] >= q['start']) & (q['date'] < q['end']) & (q['industry'] != '未分類')]
q['grp'] = np.where(q['industry'].isin(AI), 'AI', np.where(q['industry'].isin(EL), 'EO', 'NE'))
for gname in ['AI', 'NE']:
    a = q[q['grp'] == gname].groupby('date').agg(g=('g', 'mean'), i=('i', 'mean'), rng=('rng', 'median'), n=('code', 'size'))
    a = a[a['n'] >= 10].reset_index()
    a['r'] = a['g'] + a['i']
    S[gname] = finish(a)
    log[f'{gname}_n_2019+'] = round(float(a.loc[a['date'] >= '2019-01-01', 'n'].mean()), 1)
j = S['AI'][['date', 'share']].merge(S['NE'][['date', 'share']], on='date', suffixes=('_ai', '_ne'))
j['share_diff'] = j['share_ai'] - j['share_ne']
S['AI_minus_NE'] = j.merge(S['TAIEX'][['date', 'ln_rv20', 'ln_rvc', 'summer', 'month']], on='date')
# PIT 來源分類：主基準窗成分股日依 source 類別
qq = q[(q['date'] >= B0) & q['grp'].isin(['AI', 'NE'])]
cat = qq['source'].str.extract(r'^(回溯|人工推定|代碼前兩碼|證交所 ISIN|快照|tw-stock|無資料)')[0].fillna('其他')
log['pit_source_mix_main_window_AI_NE_stockdays'] = cat.value_counts().to_dict()


# ---------------- 描述
def desc(x):
    g, i, r = x['g'], x['i'], x['r']
    return dict(n=len(x), absg_bp=g.abs().mean() * 1e4, rng_pct=x['rng'].mean() * 100, VR=i.var() / g.var(),
                gapvar=g.var() / r.var(), share=x['share'].mean(), corr=np.corrcoef(g, i)[0, 1])


P = {'2019_2026': ('2019-01-01', '2026-12-04'), '2008_2018': ('2008-01-01', '2018-12-31'), 'last3y': ('2023-12-07', '2026-12-04')}
rows = []
for k in ['2330', '0050', 'TAIEX', 'AI', 'NE']:
    for pn, (a, b) in P.items():
        x = S[k][(S[k]['date'] >= a) & (S[k]['date'] <= b)]
        if len(x) > 50:
            rows.append(dict(series=k, period=pn, **desc(x)))
D = pd.DataFrame(rows)
D.to_csv(OUT + 'recompute_periods.csv', index=False, float_format='%.6g')
print(D.round(3).to_string(index=False))
yr = []
for k in ['2330', '0050', 'TAIEX']:
    for y, x in S[k].groupby(S[k]['date'].dt.year):
        if len(x) > 50:
            yr.append(dict(series=k, year=y, **desc(x)))
YR = pd.DataFrame(yr)
YR.to_csv(OUT + 'recompute_by_year.csv', index=False, float_format='%.6g')
print(YR[YR['year'] >= 2013].round(3).to_string(index=False))


# ---------------- OLS + Newey-West（Bartlett，lag 10），自寫
def ols_nw(y, X, lag=10):
    y = np.asarray(y, float)
    X = np.asarray(X, float)
    ok = np.isfinite(y) & np.isfinite(X).all(1)
    y, X = y[ok], X[ok]
    XtXi = np.linalg.pinv(X.T @ X)
    b = XtXi @ X.T @ y
    e = y - X @ b
    u = X * e[:, None]
    Sm = u.T @ u
    for l in range(1, lag + 1):
        w = 1 - l / (lag + 1)
        G = u[l:].T @ u[:-l]
        Sm += w * (G + G.T)
    V = XtXi @ Sm @ XtXi
    se = np.sqrt(np.diag(V))
    return b, se, len(y)


tr = {}
for k in ['2330', '0050', 'AI', 'NE']:
    x = S[k][(S[k]['date'] >= '2019-01-01')].dropna(subset=['share', 'ln_rng', 'ln_rv20'])
    tt = (x['date'] - pd.Timestamp('2019-01-01')).dt.days / 365.25
    for yv in ['absg', 'share', 'ln_rng']:
        b, se, _ = ols_nw(x[yv], np.column_stack([np.ones(len(x)), tt]))
        b2, se2, _ = ols_nw(x[yv], np.column_stack([np.ones(len(x)), tt, x['ln_rv20']]))
        tr[f'{k}_{yv}'] = dict(slope=b[1], t=b[1] / se[1], slope_ctrl=b2[1], t_ctrl=b2[1] / se2[1])
    for yv in ['share', 'ln_rng']:
        b, se, _ = ols_nw(x[yv], np.column_stack([np.ones(len(x)), x['summer'].astype(float), x['ln_rv20']]))
        tr[f'{k}_{yv}_summer'] = dict(slope=b[1], t=b[1] / se[1])
TR = pd.DataFrame(tr).T
TR.to_csv(OUT + 'recompute_trend_dst.csv', float_format='%.6g')
print(TR.round(5).to_string())
for pn, (a, b) in P.items():
    x = S['AI_minus_NE'][(S['AI_minus_NE']['date'] >= max(pd.Timestamp(a), pd.Timestamp('2015-02-01'))) & (S['AI_minus_NE']['date'] <= b)]
    log[f'share_diff_mean_{pn}'] = float(x['share_diff'].mean())
for k in ['2330', '0050']:
    x = S[k][(S[k]['date'] >= ('2008-01-01' if k == '2330' else '2015-01-01')) & (S[k]['date'] <= '2018-12-31')]
    log[f'{k}_2008_2018_winter_summer'] = {('summer' if sm else 'winter'): dict(share=float(v['share'].mean()), gapvar=float(v['g'].var() / v['r'].var()))
                                           for sm, v in x.groupby('summer')}

# ---------------- 指紋
fp = {}
FZ = json.load(open(R + 'agents/new10/placebo_frozen.json'))
for k in ['TAIEX', '2330', '0050', 'AI_minus_NE']:
    x = S[k][(S[k]['date'] >= B0) & (S[k]['date'] <= MAXD)]
    col = 'share_diff' if k == 'AI_minus_NE' else 'share'
    now = dict(n=len(x), sum_y=float(x[col].sum()), sum_ln_rv20=float(x['ln_rv20'].sum()), sum_ln_rvc=float(x['ln_rvc'].sum()))
    ref = FZ['baseline_fingerprint'][k]
    fp[k] = dict(mine=now, frozen={c: ref[c] for c in now},
                 max_rel_diff=max(abs(now[c] - ref[c]) / max(1, abs(ref[c])) for c in ['sum_y', 'sum_ln_rv20', 'sum_ln_rvc']))
log['fingerprint'] = fp


# ---------------- placebo（自寫）
def test(df, y, bs, br, pe, did=False, rv='ln_rvc'):
    d = df[(df['date'] >= bs) & (df['date'] <= pe)].dropna(subset=[y, rv]).copy()
    post = (d['date'] >= br).astype(float).values
    if post.sum() < 5:
        return np.nan, np.nan, np.nan
    cols = [np.ones(len(d)), post]
    if did:
        sm = d['summer'].astype(float).values
        if (sm * post).sum() < 5 or (post * (1 - sm)).sum() < 5:
            return np.nan, np.nan, np.nan
        cols += [sm, post * sm]
    cols.append(d[rv].values)
    for m in range(2, 13):
        v = (d['month'] == m).astype(float).values
        if v.sum() > 0:
            cols.append(v)
    X = np.column_stack(cols)
    b, se, _ = ols_nw(d[y].values, X)
    k = 3 if did else 1
    return b[k], se[k], b[k] / se[k]


H = [('H1', '2330', 'share', -1, False, ['3m', '6m']), ('H2', '2330', 'ln_rng', 1, False, ['3m', '6m']),
     ('H3', '0050', 'share', -1, False, ['3m', '6m']), ('H4', '0050', 'ln_rng', 1, False, ['3m', '6m']),
     ('H5', 'AI_minus_NE', 'share_diff', -1, False, ['3m', '6m']), ('H6', '2330', 'share', -1, True, ['6m'])]
zb = norm.ppf(1 - 0.05 / 11)
log['z_bonf'] = float(zb)
pl = []
plrows = []
for hid, ser, y, sg, did, wins in H:
    for w in wins:
        mo = 3 if w == '3m' else 6
        c = cal[(cal >= '2018-01-01') & (cal <= MAXD)]
        firsts = pd.Series(c, index=c).groupby([c.year, c.month]).first()
        ts, ses = [], []
        for f in firsts:
            end = f + pd.DateOffset(months=mo) - pd.Timedelta(days=1)
            if end > MAXD:
                continue
            b, se, tv = test(S[ser], y, f - pd.DateOffset(years=3), f, end, did=did)
            plrows.append(dict(cell=f'{hid}_{w}', fake=f.date(), b=b, se=se, t=tv))
            if np.isfinite(tv):
                ts.append(sg * tv)
                ses.append(se)
        ts = np.array(ts)
        q95 = float(np.quantile(ts, 0.95))
        thr = max(zb, q95)
        mde = (thr + norm.ppf(0.8)) * float(np.median(ses))
        fz = FZ['cells'][f'{hid}_{w}']
        pl.append(dict(cell=f'{hid}_{w}', n=len(ts), q95=q95, thr=thr, rate_z=float(np.mean(ts >= zb)), mde=mde,
                       n_fz=fz['n_placebo'], q95_fz=fz['q95_signed_t'], thr_fz=fz['threshold_t'], rate_fz=fz['placebo_rate_at_z_adj'],
                       mde_fz=fz['mde_80pct_power']))
PL = pd.DataFrame(pl)
PL.to_csv(OUT + 'recompute_placebo.csv', index=False, float_format='%.6g')
pd.DataFrame(plrows).to_csv(OUT + 'recompute_placebo_t.csv', index=False, float_format='%.6g')
print(PL.round(4).to_string(index=False))
# 研究員 placebo_t.csv.gz 逐筆比對
pt = pd.read_csv(R + 'agents/new10/placebo_t.csv.gz')
pt['cell'] = pt['hyp'] + '_' + pt['win']
mine = pd.DataFrame(plrows)
mine['fake'] = mine['fake'].astype(str)
cmp_ = pt.merge(mine, left_on=['cell', 'fake_break'], right_on=['cell', 'fake'], suffixes=('_r', '_m'))
log['placebo_t_rowwise'] = dict(n=int(len(cmp_)), max_abs_t_diff=float((cmp_['t_r'] - cmp_['t_m']).abs().max()))

# ---------------- 壞控制：ln_rvc 係數（主基準窗）與情境吸收量
bc = {}
for hid, ser, y, sg, did, wins in H[:5]:
    d = S[ser][(S[ser]['date'] >= B0) & (S[ser]['date'] <= MAXD)].dropna(subset=[y, 'ln_rvc'])
    cols = [np.ones(len(d)), d['ln_rvc'].values] + [(d['month'] == m).astype(float).values for m in range(2, 13)]
    b, se, _ = ols_nw(d[y].values, np.column_stack(cols))
    bc[hid] = dict(c_ln_rvc=float(b[1]), t=float(b[1] / se[1]))
log['bad_control_c'] = bc
# 2330／0050 主基準窗跳空變異占比 → 情境下收盤對收盤 ln σ 的變化
for k in ['2330', '0050']:
    x = S[k][(S[k]['date'] >= B0)]
    sg_ = x['g'].var() / (x['g'].var() + x['i'].var())
    log[f'{k}_gapvar_share_main'] = float(sg_)
    log[f'{k}_dln_sigma_shift(g*0.75,i*1.35)'] = float(0.5 * np.log(sg_ * 0.75 ** 2 + (1 - sg_) * 1.35 ** 2))
    log[f'{k}_dln_sigma_additive(i*1.35)'] = float(0.5 * np.log(sg_ + (1 - sg_) * 1.35 ** 2))

json.dump(log, open(OUT + 'recompute_log.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(log, ensure_ascii=False, indent=1, default=str))
