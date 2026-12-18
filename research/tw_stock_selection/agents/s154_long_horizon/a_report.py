#!/usr/bin/env python3
"""S154-A 長期成績單（SPEC 第一、二節）。只讀 S75 v3 既有輸出與 benchlib。用法：python3 -I -B a_report.py → results_a.json"""
import sys, json, math, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent; RS = AG.parent
assert hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest() in (HERE / 'SPEC.sha256').read_text(), 'SPEC 被改過'
V3 = AG / 's75_continuous_2008_2026' / 'v3_2026-11-25_limit7'
nv = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
S, M, E = nv['V_BRIDGE'], nv['V_MASK'], nv['0050']
bd = pd.read_csv(RS / 'benchmark/out/bench_daily.csv', parse_dates=['date']).set_index('date')
rf = bd['rf'].reindex(nv.index); assert rf.iloc[1:].notna().all()

def cagr(s, a=None, b=None):
    s = s.loc[a:b]; return float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)
def dd(s):
    d = s / s.cummax() - 1; tr = d.idxmin(); pk = s.loc[:tr].idxmax(); rec = s.loc[tr:][s.loc[tr:] >= s.loc[pk]]
    return dict(mdd=float(d.min()), peak=str(pk.date()), trough=str(tr.date()), recovered=str(rec.index[0].date()) if len(rec) else None)
def underwater(s):
    """最長水下：創高日 → 下一次創高日（期末未收復則到期末）。"""
    hi = s.cummax(); new = s >= hi; best = (0, None, None, True); last = s.index[0]
    for d, f in new.items():
        if f:
            if (d - last).days > best[0]: best = ((d - last).days, str(last.date()), str(d.date()), True)
            last = d
    if (s.index[-1] - last).days > best[0]: best = ((s.index[-1] - last).days, str(last.date()), str(s.index[-1].date()), False)
    return dict(calendar_days=best[0], from_peak=best[1], to=best[2], recovered=best[3], years=round(best[0] / 365.25, 2))
def sharpe(s):
    r = s.pct_change().dropna(); ex = r - rf.reindex(r.index); return float(ex.mean() / ex.std(ddof=1) * math.sqrt(252))
def vol(s):
    return float(s.pct_change().dropna().std(ddof=1) * math.sqrt(252))
def block(s, a=None, b=None):
    x = s.loc[a:b]; return dict(start=str(x.index[0].date()), end=str(x.index[-1].date()), cagr=cagr(x), sharpe=sharpe(x), vol=vol(x), **dd(x), start_value=float(x.iloc[0]), end_value=float(x.iloc[-1]))
lastof = lambda y: nv.index[nv.index.year == y][-1]
OUT = dict(SPEC_sha256=(HERE / 'SPEC.sha256').read_text().split()[0], source=str(V3 / 'nav_2008_2026_v3.csv.gz'), n_rows=int(len(nv)))
# ---- 合理性檢查
chk = dict(cagr=cagr(S), mdd=dd(S)['mdd'], cagr_0050=cagr(E), mdd_0050=dd(E)['mdd'])
chk['ok'] = [round(chk['cagr'] * 100, 2), round(chk['mdd'] * 100, 2), round(chk['cagr_0050'] * 100, 2), round(chk['mdd_0050'] * 100, 2)] == [23.50, -49.91, 14.54, -52.38]
OUT['sanity'] = chk; print('合理性', chk); assert chk['ok']
# ---- A1
OUT['A1_full'] = {k: dict(**block(s), underwater=underwater(s)) for k, s in (('V_BRIDGE', S), ('V_MASK', M), ('0050', E))}
# ---- A2
yl = []; ps, pe = S.iloc[0], E.iloc[0]
for y in sorted(set(nv.index.year)):
    d = lastof(y); a, b = float(S[d] / ps - 1), float(E[d] / pe - 1); yl.append(dict(year=int(y), strat=a, e0050=b, diff_pp=(a - b) * 100, win=bool(a > b))); ps, pe = S[d], E[d]
yv = pd.read_csv(V3 / 'yearly_v3.csv')
assert max(abs(r['strat'] - v) for r, v in zip(yl, yv['V_BRIDGE'])) < 1e-6 and max(abs(r["e0050"] - v) for r, v in zip(yl, yv["e0050"])) < 1e-6  # 淨值檔四捨五入到分
OUT['A2_yearly'] = yl; OUT['A2_wins'] = [int(sum(r['win'] for r in yl)), len(yl)]
# ---- A3
def rolling(n):
    idx = nv.index; days = np.array([(idx[i] - idx[i - n]).days for i in range(n, len(idx))])
    a = (S.to_numpy()[n:] / S.to_numpy()[:-n]) ** (365.25 / days) - 1; b = (E.to_numpy()[n:] / E.to_numpy()[:-n]) ** (365.25 / days) - 1
    i = int(a.argmin()); j = int((a - b).argmin())
    return dict(n_days=n, n_windows=int(len(a)), strat_min=float(a.min()), strat_min_window=[str(idx[i].date()), str(idx[i + n].date())], e0050_same_window=float(b[i]),
                strat_median=float(np.median(a)), strat_p10=float(np.percentile(a, 10)), strat_max=float(a.max()), e0050_min=float(b.min()), e0050_median=float(np.median(b)),
                share_lag_0050=float((a < b).mean()), share_negative=float((a < 0).mean()), share_negative_0050=float((b < 0).mean()),
                worst_gap_pp=float((a - b).min() * 100), worst_gap_window=[str(idx[j].date()), str(idx[j + n].date())],
                share_lag_by_end_year={int(y): float((a < b)[np.asarray(idx[n:].year == y)].mean()) for y in sorted(set(idx[n:].year))})
OUT['A3_rolling'] = {'3y_756d': rolling(756), '5y_1260d': rolling(1260)}
# ---- A4
SEG = {'2008～2012': (nv.index[0], lastof(2012)), '2013～2018': (lastof(2012), lastof(2018)), '2019～2026': (lastof(2018), nv.index[-1]), '2008～2018（合併）': (nv.index[0], lastof(2018))}
OUT['A4_segments'] = {}
for k, (a, b) in SEG.items():
    ys = [r for r in yl if pd.Timestamp(a).year + (0 if a == nv.index[0] else 1) <= r['year'] <= pd.Timestamp(b).year]
    OUT['A4_segments'][k] = dict(strat=block(S, a, b), mask=block(M, a, b), e0050=block(E, a, b), cagr_diff_pp=(cagr(S, a, b) - cagr(E, a, b)) * 100, wins=[int(sum(r['win'] for r in ys)), len(ys)], years=[r['year'] for r in ys])
# ---- A5 B-VOL
try:
    sys.path.insert(0, str(RS / 'benchmark')); import benchlib as B
    D = B.Data(start=nv.index[0]); assert D.IDX[D.t0] == nv.index[0]
    rfs = pd.Series(D.rf, index=D.IDX); end = nv.index[-1]
    sr = S.pct_change().dropna()
    def bm(df, a=None):
        r = df['ret'].iloc[1:]; r = r[r.index <= end]; base = nv.index[0]
        if a is not None: r = r[r.index > a]; base = a
        m = B.metrics(r, rfs, base); return {k: m[k] for k in ('cagr', 'vol', 'sharpe', 'mdd_daily', 'years')}
    def sm(a=None):
        r = sr if a is None else sr[sr.index > a]; m = B.metrics(r, rfs, nv.index[0] if a is None else a); return {k: m[k] for k in ('cagr', 'vol', 'sharpe', 'mdd_daily', 'years')}
    cal_ok = bool(D.IDX[D.t0:][D.IDX[D.t0:] <= end].equals(nv.index))
    sig1, n1 = B.sigma_star_from_returns(sr, nv.index[0], lastof(2012)); sigx = B.log_vol(sr)
    b20 = bd['BVOL20'].reindex(nv.index[1:]); b50 = bd['B0050'].reindex(nv.index[1:])
    A5 = dict(calendar_same_as_nav=cal_ok, strategy=sm(), strategy_from_2013=sm(lastof(2012)),
              B0050=bm(B.b_0050(D)), B0050_from_2013=bm(B.b_0050(D), lastof(2012)),
              BVOL20_existing_file=dict(note='bench_daily.csv 既有欄（基期 2007-12-31），取 2008-01-03～2026-10-22 的日報酬連乘', **{k: v for k, v in B.metrics(b20, rfs, nv.index[0]).items() if k in ('cagr', 'vol', 'sharpe', 'mdd_daily')}),
              BVOL_exante=dict(sigma_star=sig1, sigma_train=[str(nv.index[0].date()), str(lastof(2012).date())], n_days=n1, full=bm(B.b_vol(D, sig1)), from_2013=bm(B.b_vol(D, sig1), lastof(2012)), avg_exposure=float(B.b_vol(D, sig1)['x'].iloc[1:].mean())),
              BVOL_expost=dict(sigma_star=sigx, full=bm(B.b_vol(D, sigx)), avg_exposure=float(B.b_vol(D, sigx)['x'].iloc[1:].mean()), note='用到全期資訊，只供參考'),
              benchlib_e50_file=str(B.E50_FILE), e50_first=str(D.e50.index[0].date()))
except Exception as ex:
    A5 = dict(status='資料不足', error=repr(ex))
OUT['A5_bvol'] = A5
json.dump(OUT, open(HERE / 'results_a.json', 'w'), ensure_ascii=False, indent=1)
p = lambda x: f'{x * 100:.2f}%'
for k, v in OUT['A1_full'].items(): print(k, p(v['cagr']), 'Sharpe', round(v['sharpe'], 3), 'vol', p(v['vol']), 'MDD', p(v['mdd']), v['peak'], v['trough'], v['recovered'], 'UW', v['underwater'], round(v['end_value']))
print('wins', OUT['A2_wins'])
for k, v in OUT['A3_rolling'].items(): print(k, {a: (b if not isinstance(b, dict) else '') for a, b in v.items()})
for k, v in OUT['A4_segments'].items(): print(k, 'S', p(v['strat']['cagr']), round(v['strat']['sharpe'], 2), p(v['strat']['mdd']), '| 0050', p(v['e0050']['cagr']), round(v['e0050']['sharpe'], 2), p(v['e0050']['mdd']), '| diff', round(v['cagr_diff_pp'], 2), v['wins'], '| MASK', p(v['mask']['cagr']))
print(json.dumps(A5, ensure_ascii=False, indent=1))
