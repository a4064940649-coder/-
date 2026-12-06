"""MON-08 監控：抽 00632R／0050 日 K（本機 raw/tsd_extra/daily），存到 scratchpad 快取；B 項資料檢查。python3 -I -B m_data.py"""
import glob, json
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / 'raw'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon08'); SCR.mkdir(parents=True, exist_ok=True)
rows = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))):
    d = pd.read_parquet(f, columns=['date', 'code', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change'])
    rows.append(d[d.code.isin(['00632R', '0050'])])
px = pd.concat(rows); px['date'] = pd.to_datetime(px['date'])
px.to_csv(SCR / 'px.csv', index=False)
out = {}
for c in ['00632R', '0050']:
    s = px[px.code == c].sort_values('date').reset_index(drop=True)
    out[c] = dict(first=str(s.date.iloc[0].date()), last=str(s.date.iloc[-1].date()), n=len(s),
                  n_zero_vol=int((s.volume.fillna(0) == 0).sum()), n_nan_open=int(s.open.isna().sum()))
    s['prevc'] = s.close.shift(1)
    s['implied_prev'] = s.close - s.change
    bad = s[(s.implied_prev - s.prevc).abs() > 0.011].dropna(subset=['prevc'])
    out[c]['close_minus_change_ne_prevclose'] = [dict(date=str(r.date.date()), prevc=r.prevc, close=r.close, change=r.change, open=r.open)
                                                 for r in bad.itertuples()][:10]
    out[c]['gaps_gt_5_caldays'] = [[str(a.date()), str(b.date())] for a, b in zip(s.date[:-1], s.date[1:]) if (b - a).days > 5]
for c, a, b in [('00632R', '2024-12-01', '2024-12-16'), ('0050', '2025-06-06', '2025-06-24')]:
    s = px[(px.code == c) & (px.date >= a) & (px.date <= b)].sort_values('date')
    out[f'{c}_window_{a}'] = s[['open', 'close', 'change', 'volume']].assign(date=s.date.dt.strftime('%Y-%m-%d')).to_dict('records')
json.dump(out, open(Path(__file__).with_name('m_data.json'), 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:6000])
