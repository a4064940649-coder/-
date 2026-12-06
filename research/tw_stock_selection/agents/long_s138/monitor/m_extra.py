"""MON-08 監控 D1 補充：用監控員自算淨值核 FINDINGS 的逐年、回撤日期、v2×2 等數字。python3 -I -B m_extra.py"""
import json, sys
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m_recalc as M
out = {}
for ver, fn in [('v3_strict', 'base_daily_v3.csv.gz'), ('v2_x2', 'base_daily_v2_x2.csv.gz')]:
    b = M.load_base(fn); cm = 2.0 if 'x2' in ver else 1.0
    orig = b.navC.loc['2015-01-13':] / b.navC.loc['2015-01-13'] * 1e6
    g2, h2, _ = M.run_etf(b, 1.0, cm=cm); g1, _, _ = M.run_etf(b, 0.5, cm=cm)
    o = {}
    for nm, s in [('orig', orig), ('G2', g2), ('G1', g1)]:
        o[nm] = {k: M.stats(s, *w) for k, w in {'Pa': ('2015-01', '2018-12'), 'Pb': ('2019-01', '2026-10'), '全段': ('2015-01', '2026-10')}.items()}
        o[nm]['逐年'] = {str(y): round((s[s.index.year == y].iloc[-1] / (s[s.index.year < y].iloc[-1] if y > 2015 else s.iloc[0]) - 1) * 100, 2) for y in range(2015, 2027)}
        sa = s.loc[:'2018-12-31']; dd = sa / sa.cummax() - 1; tr = dd.idxmin(); pk = sa.loc[:tr].idxmax()
        o[nm]['Pa回撤'] = [str(pk.date()), str(tr.date()), round(float(dd.min()) * 100, 2)]
    o['G2_2024-12-11_帳戶'] = round(float(g2.loc['2024-12-11']))
    out[ver] = o
json.dump(out, open(HERE / 'm_extra.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
