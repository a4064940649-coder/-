# MON-28 m4b：C 主路徑交易明細逐筆對照（m4 的鍵比對出現 False，查原因）
import sys, pickle
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool')); import longtool as T
P, U = T.panel(); T._set_version('v3')
SIG = pickle.load(open('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon28/signals.pkl', 'rb'))
SG0 = T._signal(P, U, T.surge_rt('B2'), 0, None)[0]
kw = dict(cost=T.COSTS['strict'], cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None)
a = pd.concat([T.simulate_lt(P, SG0, U, capital=5e5, **kw)[1].assign(sl='E0'), T.simulate_lt(P, SIG[('PX', 0, 'Q')], U, capital=5e5, **kw)[1].assign(sl='Q')])
b = pd.read_csv(HERE.parent / 'trades_main.csv.gz'); b = b[b.run == 'C']
A = pd.DataFrame(dict(sl=a.sl.values, code=a.code.astype(str).values, ent=pd.to_datetime(a.ent_date).dt.strftime('%Y-%m-%d').values, pnl=a.pnl.astype(float).values))
B = pd.DataFrame(dict(sl=b.sleeve.values, code=b.code.astype(str).str.zfill(4).values, ent=b.ent_date.values, pnl=b.pnl.astype(float).values))
m = A.merge(B, on=['sl', 'code', 'ent'], how='outer', suffixes=('_m', '_r'), indicator=True)
print(m['_merge'].value_counts().to_dict(), 'max |pnl diff|', float((m.pnl_m - m.pnl_r).abs().max()))
