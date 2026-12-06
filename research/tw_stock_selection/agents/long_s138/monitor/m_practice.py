"""MON-08 監控 D：100 萬帳戶實務抽查（用 m_recalc.json 的自算調整紀錄＋原始日 K 成交金額）。python3 -I -B m_practice.py"""
import json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon08')
px = pd.read_csv(SCR / 'px.csv', parse_dates=['date'])
R = px[px.code == '00632R'].set_index('date').sort_index()
E = px[px.code == '0050'].set_index('date').sort_index()
lg = json.load(open(HERE / 'm_recalc.json'))['v3_strict|G2|調整']['log']
res = dict(rows=[])
for x in lg:
    t = pd.Timestamp(x['date']); f = abs(x['trade_00632R']) / x['T']
    amt_fixed = f * 1e6
    res['rows'].append(dict(date=x['date'], 占帳戶=round(f * 100, 2), 固定100萬金額=round(amt_fixed), 占00632R成交金額=round(amt_fixed / R.loc[t, 'amount'] * 100, 4),
                            成長帳戶金額=round(abs(x['trade_00632R'])), 成長帳戶占比=round(abs(x['trade_00632R']) / R.loc[t, 'amount'] * 100, 4),
                            raw_open_00632R=R.loc[t, 'open'], raw_open_0050=E.loc[t, 'open']))
df = pd.DataFrame(res['rows'])
res['固定100萬_最大占比%'] = float(df['占00632R成交金額'].max()); res['固定100萬_最大占比日'] = df.loc[df['占00632R成交金額'].idxmax(), 'date']
res['占帳戶_中位數%'] = float(df['占帳戶'].median()); res['占帳戶_最大%'] = float(df['占帳戶'].max()); res['最大日'] = df.loc[df['占帳戶'].idxmax(), 'date']
res['固定100萬_最小金額'] = float(df['固定100萬金額'].min())
res['成長帳戶_最大金額'] = float(df['成長帳戶金額'].max()); res['成長帳戶_最大金額日'] = df.loc[df['成長帳戶金額'].idxmax(), 'date']
res['成長帳戶_最大占比%'] = float(df['成長帳戶占比'].max()); res['成長帳戶_最大占比日'] = df.loc[df['成長帳戶占比'].idxmax(), 'date']
res['盤中零股前次數'] = int((pd.to_datetime(df.date) < pd.Timestamp('2020-10-26')).sum())
res['交易日開盤價00632R_範圍'] = [float(df.raw_open_00632R.min()), float(df.raw_open_00632R.max())]
r2 = R.loc[:'2026-10-22']
res['00632R_各年日成交金額中位數_億'] = {str(y): round(float(g.amount.median()) / 1e8, 2) for y, g in r2.groupby(r2.index.year)}
json.dump(res, open(HERE / 'm_practice.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: v for k, v in res.items() if k != 'rows'}, ensure_ascii=False, default=str))
print(df.to_string())
