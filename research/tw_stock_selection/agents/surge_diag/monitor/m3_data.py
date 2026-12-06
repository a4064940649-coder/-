#!/usr/bin/env python3
"""MON-33：B2／B4 抽查＋S47 閒置口徑對照。一律 python3 -I -B。只寫 monitor/m3_out.json。
B2：抽 12 筆交易（6 筆 2015 前、6 筆 2015 後），面板的進場日開盤、訊號日收盤、出場日開盤 對 原始日 K
    （2015 前 raw/pre2015/asoul_twse_2007_2015H1.csv.gz；2015 起 raw/tsd_extra/daily/YYYY/YYYY-MM.parquet）。
B4：規模中性前 10 大贏家的報酬，對原始開盤價比（出場開盤÷進場開盤−1）——差異應只來自成本與除權息。
"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa
P, U = T.panel(); IDX = P.IDX
r = T.run(); tr = r.trades_j.copy(); nav = r.nav
tr['c'] = tr.pnl / nav.reindex(IDX[tr.ent_t.values - 1]).values
pre = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close'])
pre['date'] = pd.to_datetime(pre['date']); pre = pre.set_index(['date', 'code'])
_cache = {}


def raw_px(d, code):
    d = pd.Timestamp(d)
    if d < pd.Timestamp('2015-01-01'):
        try:
            x = pre.loc[(d, code)]; return float(x['open']), float(x['close'])
        except KeyError:
            return None
    f = RAW / f'tsd_extra/daily/{d.year}/{d.year}-{d.month:02d}.parquet'
    if f not in _cache:
        _cache[f] = pd.read_parquet(f, columns=['date', 'code', 'open', 'close']).assign(date=lambda z: pd.to_datetime(z['date'])).set_index(['date', 'code'])
    try:
        x = _cache[f].loc[(d, code)]
        if isinstance(x, pd.DataFrame):
            x = x.iloc[0]
        return float(x['open']), float(x['close'])
    except KeyError:
        return None


rng = np.random.default_rng(33)
early = tr[IDX[tr.ent_t.values] < pd.Timestamp('2014-12-01')].index.values
late = tr[IDX[tr.ent_t.values] >= pd.Timestamp('2015-02-01')].index.values
pick = list(rng.choice(early, 6, replace=False)) + list(rng.choice(late, 6, replace=False))
b2 = []
for i in pick:
    x = tr.loc[i]; code = str(x.code); j = int(x.j)
    rec = dict(code=code, ent=str(IDX[x.ent_t].date()), exit=str(IDX[x.exit_t].date()), why=x.why)
    for lab, t, kind in (('ent_open', x.ent_t, 0), ('sig_close', x.ent_t - 1, 1), ('exit_open', x.exit_t, 0)):
        pv = float(P.O[t, j]) if kind == 0 else float(P.C[t, j])
        rw = raw_px(IDX[t], code)
        rv = None if rw is None else rw[kind]
        rec[lab] = dict(panel=pv, raw=rv, same=(rv is not None and abs(pv - rv) < 1e-6))
    b2.append(rec)
dc = tr.sort_values('c', ascending=False).iloc[:10]
b4 = []
for x in dc.itertuples():
    o1 = raw_px(IDX[x.ent_t], str(x.code)); o2 = raw_px(IDX[x.exit_t], str(x.code))
    rr = None if (o1 is None or o2 is None) else o2[0] / o1[0] - 1
    b4.append(dict(code=str(x.code), ent=str(IDX[x.ent_t].date()), exit=str(IDX[x.exit_t].date()), why=x.why, engine_ret=round(x.ret * 100, 2),
                   raw_open_ratio=None if rr is None else round(rr * 100, 2), panel_open_ratio=round((P.O[x.exit_t, x.j] / P.O[x.ent_t, x.j] - 1) * 100, 2),
                   panel_CF_ratio=round((P.CF[x.exit_t - 1, x.j] / P.CF[x.ent_t, x.j] - 1) * 100, 2)))
d = r.daily
idle_nav = (1 - d.stockfrac) - d.B / d.navC
first15 = tr[IDX[tr.ent_t.values] >= pd.Timestamp('2015-01-01')].ent_t.min()
s47 = dict(idle_of_nav_from_2015=round(float(idle_nav.loc[IDX[first15]:].mean()) * 100, 1),
           idle_of_nav_from_2019=round(float(idle_nav.loc['2019-01-01':].mean()) * 100, 1),
           idle_of_nav_full=round(float(idle_nav.mean()) * 100, 1),
           sat_idle_of_sat_from_2015=round(float((1 - d.stockfrac / (1 - d.B / d.navC)).loc[IDX[first15]:].mean()) * 100, 1))
out = dict(B2=b2, B2_all_same=all(v['same'] for rec in b2 for k, v in rec.items() if isinstance(v, dict)), B4_top10=b4, S47_compare=s47)
(HERE / 'm3_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
print(json.dumps(out, ensure_ascii=False, indent=0, default=str))
