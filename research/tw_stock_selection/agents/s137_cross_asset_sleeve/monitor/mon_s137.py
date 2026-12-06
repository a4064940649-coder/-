#!/usr/bin/env python3
"""MON-04 監控員獨立檢查 S137（不 import 原研究程式）。python3 -I -B mon_s137.py
1) 自建 00679B／00635U 含息報酬（raw/tsd_extra/daily＋otc_exright＋twt49u），與研究的 etf_tr.csv.gz 比對；抽除息事件。
2) 重建「0050 日曆」版（原 prep 的錯誤日曆）看 2021 以前是否逐列相同、訓練期數字是否不變。
3) 用 navs_official.csv.gz（E0|W10_70、0050）＋自建 ETF 報酬重算 G3／G2（訓練與驗證）年化、MDD。
輸出 monitor/mon_s137_out.json（只含報酬率與統計，無原始價格以外的敏感資料）。"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[2]                 # research/tw_stock_selection
RAW = TOP / 'raw'
ROOT = TOP.parents[1]                 # repo root
OUT = {}

# ---------- 1. 自建含息 ----------
CODES = ['0050', '00679B', '00635U']
px = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'volume'])
    px.append(d[d.code.isin(CODES)])
px = pd.concat(px); px['date'] = pd.to_datetime(px['date']); px = px.drop_duplicates(['date', 'code'])
ev = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/otc_exright/*/*.parquet'))):
    e = pd.read_parquet(f); ev.append(e[e.code.isin(CODES)][['date', 'code', 'prev_close', 'ref_price', 'value']])
for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz'))):
    e = pd.read_csv(f, dtype={'code': str}); ev.append(e[e.code.isin(CODES)][['date', 'code', 'prev_close', 'ref_price', 'value']])
ev = pd.concat(ev); ev['date'] = pd.to_datetime(ev['date'].astype(str)); ev = ev.drop_duplicates(['date', 'code'])


def tr(code, cal):
    x = px[px.code == code].set_index('date').sort_index()
    x = x.reindex(cal[cal >= x.index[0]])
    c = x.close.ffill(); o = x.open.where(x.close.notna(), c).fillna(c)
    dv = ev[ev.code == code].set_index('date')['value'].reindex(x.index).fillna(0.0)
    p = c.shift(1)
    return pd.DataFrame({'r_cc': (c + dv) / p - 1, 'r_on': (o + dv) / p - 1, 'r_id': c / o - 1, 'close': c, 'div': dv,
                         'vol': x.volume})


cal_union = pd.DatetimeIndex(sorted(px.date.unique()))
mine = {c: tr(c, cal_union) for c in ['00679B', '00635U']}
res = pd.read_csv(HERE.parent / 'etf_tr.csv.gz', parse_dates=['date'])
cmp = {}
for c in mine:
    r = res[res.code == c].set_index('date')
    m = mine[c].reindex(r.index)
    cmp[c] = {k: float((m[k] - r[k]).abs().max()) for k in ['r_cc', 'r_on', 'r_id']}
    cmp[c]['n_rows_research'] = int(len(r)); cmp[c]['n_rows_mine'] = int(mine[c].dropna(subset=['r_cc']).shape[0] + 1)
    cmp[c]['zero_volume_days'] = int((mine[c].vol.fillna(0) == 0).sum())
    cmp[c]['big_moves_gt6pct'] = {str(k.date()): round(float(v), 4) for k, v in mine[c].r_cc[mine[c].r_cc.abs() > 0.06].items()}
OUT['etf_compare_vs_research'] = cmp
# 抽 3 次 00679B 除息：前收＝日 K 前一日收盤、參考價＝前收−配息、當日含息報酬
e679 = ev[ev.code == '00679B'].sort_values('date')
OUT['n_div_00679B'] = int(len(e679)); OUT['sum_div_00679B_to_2026-10-31'] = float(e679[e679.date <= '2026-10-31'].value.sum())
OUT['n_div_00679B_all'] = float(e679.value.sum())
samp = []
for dt in ['2018-03-06', '2022-08-19', '2025-05-22']:
    rows = e679[e679.date >= dt].iloc[0]
    d = rows.date; m = mine['00679B']
    k = m.index.get_loc(d)
    samp.append(dict(date=str(d.date()), div=float(rows.value), ev_prev_close=float(rows.prev_close), ev_ref=float(rows.ref_price),
                     dk_prev_close=float(m.close.iloc[k - 1]), dk_close=float(m.close.iloc[k]),
                     tr_mine=float(m.r_cc.iloc[k]), price_only=float(m.close.iloc[k] / m.close.iloc[k - 1] - 1),
                     tr_research=float(res[(res.code == '00679B') & (res.date == d)].r_cc.iloc[0])))
OUT['div_samples_00679B'] = samp
OUT['events_00635U'] = int((ev.code == '00635U').sum())

# ---------- 2. 舊日曆（0050 交易日）重建 ----------
cal50 = pd.DatetimeIndex(sorted(px[px.code == '0050'].date.unique()))
old = {c: tr(c, cal50) for c in ['00679B', '00635U']}
OUT['old_calendar'] = {}
for c in old:
    a = old[c].loc[:'2021-12-31']; b = mine[c].loc[:'2021-12-31']
    OUT['old_calendar'][c] = dict(rows_equal=bool(a.index.equals(b.index)),
                                  max_diff=float((a[['r_cc', 'r_on', 'r_id']] - b[['r_cc', 'r_on', 'r_id']]).abs().max().max()),
                                  missing_days_after_2021=[str(x.date()) for x in mine[c].index.difference(old[c].index) if x.year >= 2022])

# ---------- 3. 正式淨值重算 ----------
nv = pd.read_csv(ROOT / 'xq_scripts/site/navs_official.csv.gz', parse_dates=['date']).set_index('date')
A_ = nv['E0|W10_70']; E_ = nv['0050']
bd = pd.read_csv(TOP / 'agents/s135_hedge_switch/base_daily.csv.gz', parse_dates=['date']).set_index('date')
exec_days = set(bd.index[bd.exec_day])        # 只借換股日日期（排程），淨值一律用正式檔
OUT['base_daily_vs_official_maxreldiff'] = float((bd.navC / A_.reindex(bd.index) - 1).abs().max())
FEE = 0.001425 * 0.28; CB = FEE + 0.001; CS = FEE + 0.001 + 0.001


def met(r):
    eq = (1 + r).cumprod(); n = len(r)
    return dict(n=n, cagr=float(eq.iloc[-1] ** (245 / n) - 1), mdd=float((eq / eq.cummax() - 1).min()))


def sim(wts, a, z, use_open=False):
    """收盤口徑：每個換股執行日用『前一日收盤』拉回比例（正式檔沒有開盤淨值）。
    use_open=True：改用 base_daily 的開盤淨值 navO/e50O 在當日開盤換（研究同口徑的敏感度）。"""
    idx = A_.index; d = idx[(idx >= a) & (idx <= z)]
    R = {c: mine[c].reindex(idx) for c in wts}
    Aa, B, X = 1.0, 0.0, {c: 0.0 for c in wts}
    nav = []
    k0 = idx.get_loc(d[0])
    for k in range(k0, k0 + len(d)):
        day = idx[k]; reb = (k == k0) or (day in exec_days)
        if use_open:
            Aa *= bd.navO[day] / bd.navC[idx[k - 1]]; B *= bd.e50O[day] / bd.e50C[idx[k - 1]]
            for c in wts: X[c] *= 1 + R[c].r_on[day]
        if reb:
            V = Aa - B + sum(X.values()); dx = {c: wts[c] * V - X[c] for c in wts}
            cst = sum(abs(v) * (CB if v > 0 else CS) for v in dx.values())
            net = sum(dx.values()); cst += abs(net) * (CS if net > 0 else CB)
            V -= cst
            for c in wts: X[c] = wts[c] * V
            B = sum(wts.values()) * V; Aa = V
        if use_open:
            Aa *= bd.navC[day] / bd.navO[day]; B *= bd.e50C[day] / bd.e50O[day]
            for c in wts: X[c] *= 1 + R[c].r_id[day]
        else:
            Aa *= A_.iloc[k] / A_.iloc[k - 1]; B *= E_.iloc[k] / E_.iloc[k - 1]
            for c in wts: X[c] *= 1 + R[c].r_cc[day]
        nav.append(Aa - B + sum(X.values()))
    s = pd.Series([1.0] + nav, index=[idx[k0 - 1]] + list(d))
    return s.pct_change().iloc[1:]


CELLS = {'G3_BG30': {'00679B': 0.15, '00635U': 0.15}, 'G2_G30': {'00635U': 0.30}, 'G1_B30': {'00679B': 0.30}}
PER = {'train': ('2017-01-18', '2021-12-31'), 'valid': ('2022-01-03', '2026-10-22')}
rt = json.load(open(HERE.parent / 'results_train.json')); rv = json.load(open(HERE.parent / 'results_valid.json'))
rec = {}
for p, (a, z) in PER.items():
    base = A_.pct_change().loc[a:z]
    rec[p] = {'base_official': met(base)}
    rr = rt if p == 'train' else rv
    rec[p]['base_research'] = dict(cagr=rr['base']['CAGR'], mdd=rr['base']['maxDD'])
    for nm, w in CELLS.items():
        rec[p][nm] = dict(close_basis=met(sim(w, a, z)), open_basis=met(sim(w, a, z, True)),
                          research=dict(cagr=rr['cells'][nm]['CAGR'], mdd=rr['cells'][nm]['maxDD']))
OUT['recompute'] = rec
# 凍結格日報酬檔對照
vd = pd.read_csv(HERE.parent / 'valid_daily_G3_BG30.csv.gz', parse_dates=[0]).set_index(pd.read_csv(HERE.parent / 'valid_daily_G3_BG30.csv.gz').columns[0])
vd.index = pd.to_datetime(vd.index)
mo = sim(CELLS['G3_BG30'], *PER['valid'], use_open=True)
OUT['valid_daily_G3_vs_mine_open_basis'] = dict(max_abs_diff=float((mo - vd['ret'].reindex(mo.index)).abs().max()),
                                                file_metrics=met(vd['ret']))

# ---------- 4. FINDINGS 中 results 檔找不到的數字（最大回撤區間）＋可算的空頭段 ----------
def seg(r, a, z):
    x = r.loc[a:z]; eq = (1 + x).cumprod(); return dict(ret=float(eq.iloc[-1] - 1), mdd=float((eq / eq.cummax() - 1).min()))
def dd_window(r):
    eq = (1 + r).cumprod(); dd = eq / eq.cummax() - 1; t = dd.idxmin(); pk = eq.loc[:t].idxmax(); return str(pk.date()), str(t.date()), float(dd.min())
g3v = sim(CELLS['G3_BG30'], *PER['valid'], use_open=True); g3t = sim(CELLS['G3_BG30'], *PER['train'], use_open=True)
bv = A_.pct_change().loc[PER['valid'][0]:PER['valid'][1]]; bt = A_.pct_change().loc[PER['train'][0]:PER['train'][1]]
pk, tr_, m = dd_window(bv)
OUT['mdd_window'] = dict(base=(pk, tr_, m), G3=dd_window(g3v))
eq = (1 + g3v).cumprod(); OUT['G3_in_base_window'] = dict(ret=float(eq.loc[tr_] / eq.loc[pk] - 1), inner_mdd=seg(g3v.loc[pk:tr_].iloc[1:], pk, tr_)['mdd'])
for c, s_ in [('0050', E_.pct_change()), ('00679B', mine['00679B'].r_cc), ('00635U', mine['00635U'].r_cc)]:
    x = (1 + s_.loc[pk:tr_].iloc[1:]).prod() - 1; OUT.setdefault('assets_in_base_window', {})[c] = float(x)
OUT['bears'] = {k: dict(base=seg(b_, a, z), G3=seg(g_, a, z)) for k, (a, z), b_, g_ in [
    ('2018', ('2018-01-01', '2018-12-31'), bt, g3t), ('2020上半', ('2020-01-01', '2020-06-30'), bt, g3t),
    ('2022', ('2022-01-01', '2022-12-31'), bv, g3v), ('2024-07～2025-04', ('2024-07-01', '2025-04-30'), bv, g3v)]}
json.dump(OUT, open(HERE / 'mon_s137_out.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(OUT, ensure_ascii=False, indent=1))
