# -*- coding: utf-8 -*-
"""MON-43 B2：選中格隨機 20 筆交易的進場／出場開盤價（40 個日期×代號）對第二來源 data_panel open（上市；與 tsd／asoul／tpex_hist 不同管線）。
另：ev_placement_detail 代號是否 ⊂ E3 代號（SELECTION「明細表只抓 E3 公司」）。輸出 b2_check.txt。"""
from pathlib import Path
import numpy as np, pandas as pd
RS = Path('/home/user/-/research/tw_stock_selection'); HERE = Path(__file__).resolve().parent
out = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); out.append(s)
T = pd.read_csv(HERE / 'recompute_trades_FIRST_H20.csv', dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
import sys; sys.path.insert(0, str(HERE)); import mon43_panel as MP
Px = MP.prices().set_index(['code', 'date'])
op = pd.read_parquet(RS / 'data_panel/panel/open.parquet')
S = T[T.code.isin(op.columns)].sample(20, random_state=43)
rows = []
for r in S.itertuples():
    for lab, d in (('進場', r.ent_date), ('出場', r.exit_date)):
        a = Px.open.get((r.code, d), np.nan); src = Px.pri.get((r.code, d), -1); b = op[r.code].get(d, np.nan)
        rows.append(dict(case_id=r.case_id, kind=lab, date=d.date(), engine_open=a, src=src, dpanel_open=b, diff=a - b))
B = pd.DataFrame(rows); B.to_csv(HERE / 'b2_open_sample.csv', index=False)
P(f'B2：{len(B)} 個日期×代號；data_panel 有值 {int(B.dpanel_open.notna().sum())}；差 0 {int((B["diff"].abs() < 1e-9).sum())}；最大差 {B["diff"].abs().max()}')
P(B.to_string())
E = pd.read_csv(RS / 'raw/ext_events/events/ev_takeover.csv.gz', dtype=str); e3 = set(E[E['class'] == 'E3'].stock_id)
D = pd.read_csv(RS / 'raw/ext_events/events/ev_placement_detail.csv.gz', dtype=str); dc = set(D.stock_id)
P(f'明細表代號 {len(dc)}；在 E3 代號中 {len(dc & e3)}；不在 {len(dc - e3)}')
(HERE / 'b2_check.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')
