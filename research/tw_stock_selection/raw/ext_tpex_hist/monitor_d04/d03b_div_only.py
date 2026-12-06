# MON-D04：純除息列 ref ＝ 前收 − 現金股利（四捨五入到 0.01）
import pandas as pd, numpy as np, json
from pathlib import Path
O = pd.read_parquet('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist/tables/otc_exright_official_2007_2014.parquet')
O = O[O.valid]
d = O[O.kind_raw=='除息']
e = (d.prev_close - d.cash_div - d.ref_price).abs()
w = O[O.kind_raw!='除息']
r = {'div_only_rows': len(d), 'div_only_exact_le_0.006': int((e<=0.006).sum()), 'div_only_bad': d[e>0.006][['date','code','prev_close','cash_div','ref_price']].astype(str).values.tolist()[:10],
     'by_kind': O.kind_raw.value_counts().to_dict(), 'cash_eq_div_value': int(np.isclose(O.cash_div, O.div_value, atol=1e-6).sum())}
print(json.dumps(r, ensure_ascii=False, indent=1)); json.dump(r, open(Path(__file__).with_name('out_d03b.json'),'w'), ensure_ascii=False, indent=1)
